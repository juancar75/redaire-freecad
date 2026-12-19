# SPDX-License-Identifier: GPL-3.0-or-later
"""Terminales de catálogo: selección de medida y pérdida de carga a partir de la tabla del fabricante.

Cada catálogo (redaire/catalogs/*.json) da, por grupo de medidas con la misma área efectiva,
tres o más puntos (Q, LwA, ΔPt, X, Vk). Interpolación:
  - ΔPt: ley potencial entre puntos (lineal en log-log), ΔP ∝ Q^n;
  - LwA: lineal en log10(Q) (las tablas siguen ≈ 50·log Q);
  - X y Vk: lineal en Q.
Fuera del rango de la tabla: por debajo del primer punto se extrapola con ΔP ∝ Q² y se marca
"EXTRAPOLADO"; por encima del último punto la medida no se selecciona (fuera de catálogo).
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from typing import Dict, List, Optional

CATALOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalogs")
_CACHE: Dict[str, dict] = {}


def catalogs() -> Dict[str, dict]:
    """Catálogos de terminales de redaire/catalogs/*.json y de la biblioteca propia (core/userlib), por clave de
    modelo (se leen una vez). Una rejilla propia no puede llamarse como una de serie: si pasa, manda la de serie."""
    if not _CACHE:
        for fn in sorted(os.listdir(CATALOG_DIR)):
            if fn.endswith(".json"):
                with open(os.path.join(CATALOG_DIR, fn), encoding="utf-8") as f:
                    c = json.load(f)
                _CACHE[c["model"]] = c
        from . import userlib
        for path in userlib.files("rejillas"):
            try:
                c = userlib.read(path)
            except (OSError, ValueError):
                continue
            if c.get("model") and c["model"] not in _CACHE and c.get("groups"):
                _CACHE[c["model"]] = dict(c, user=True)
    return _CACHE


def models() -> List[str]:
    """Lista para el desplegable Modelo: 'manual' + claves de catálogo."""
    return ["manual"] + sorted(catalogs())


@dataclass
class Selection:
    """Medida elegida de un catálogo con su ΔP, LwA, alcance, Vk y fuente (EXTRAPOLADO si sale del rango)."""
    model: str
    size: str
    dp: float
    lwa: Optional[float]
    x: Optional[float]                  # alcance (None en rejillas de retorno)
    vk: Optional[float]
    source: str
    extrapolated: bool = False


def _seg(qs, q):
    """Índices (i, i+1) del intervalo de la tabla de caudales que contiene q."""
    for i in range(1, len(qs)):
        if q <= qs[i]:
            return i - 1, i
    return len(qs) - 2, len(qs) - 1


def evaluate(group: dict, q: float, cat: dict, size: str) -> Optional[Selection]:
    """Evalúa una medida de catálogo a caudal q: ΔP por ley potencial (log-log), LwA lineal en log Q.

    Devuelve None si q supera el caudal máximo de la tabla.
    """
    qs = group["q"]
    if q > qs[-1] * 1.0001:
        return None
    extra = q < qs[0]
    if extra:
        dp = group["dp"][0] * (q / qs[0]) ** 2
        lwa = group["lwa"][0] + 50 * math.log10(q / qs[0]) if group.get("lwa") else None
        x = group["x"][0] * q / qs[0] if "x" in group else None
        vk = group["vk"][0] * q / qs[0] if "vk" in group else None
    else:
        i, j = _seg(qs, q)
        t = (q - qs[i]) / (qs[j] - qs[i])
        tl = math.log(q / qs[i]) / math.log(qs[j] / qs[i])
        dp = math.exp(math.log(group["dp"][i]) + tl * (math.log(group["dp"][j]) - math.log(group["dp"][i])))
        lwa = group["lwa"][i] + tl * (group["lwa"][j] - group["lwa"][i]) if group.get("lwa") else None
        x = group["x"][i] + t * (group["x"][j] - group["x"][i]) if "x" in group else None
        vk = group["vk"][i] + t * (group["vk"][j] - group["vk"][i]) if "vk" in group else None
    src = cat["source"] + (" — EXTRAPOLADO por debajo de la tabla (ΔP ∝ Q²)" if extra else "")
    if group.get("plate"):
        src += f"; placa {group['plate']}"
    if group.get("neck"):
        src += f"; conexión plénum Ø{group['neck']}"
    if "spacing" in group:
        i2, j2 = _seg(qs, min(max(q, qs[0]), qs[-1]))
        t2 = (min(max(q, qs[0]), qs[-1]) - qs[i2]) / (qs[j2] - qs[i2])
        b = group["spacing"][i2] + t2 * (group["spacing"][j2] - group["spacing"][i2])
        src += f"; separación entre difusores B ≈ {b:.1f} m"
    return Selection(cat["model"], size, dp, lwa, x, vk, src, extra)


def duct_ok(cat: dict, size: str, duct_d: Optional[float]):
    """Compatibilidad altura de rejilla / Ø de conducto (rejillas para conducto circular)."""
    rng = cat.get("duct_range")
    if not rng or duct_d is None:
        return True, ""
    h = str(int(parse_size(size)[1]))
    lo, hi = rng.get(h, (None, None))
    if lo is None:
        return False, f"altura {h} mm sin rango de Ø en la ficha"
    if lo <= duct_d <= hi:
        return True, ""
    return False, f"altura {h} mm solo para conducto Ø{lo}-{hi} (hay Ø{duct_d:.0f})"


def louver_area(size: str) -> float:
    """Área frontal Af (m²) de una persiana 210-TA de medida «LxH» (mm): Af = (L − 0,014)(H − 0,109),
    según la ficha KOOLAIR Serie 100-200 (ver ``source`` de koolair_210ta.json)."""
    L, H = parse_size(size)
    return (L / 1000 - 0.014) * (H / 1000 - 0.109)


def _louver(cat: dict, q: float, size: str, direction: str) -> Optional[Selection]:
    """Persianas/tomas (210-TA): velocidad frontal en el área libre y ΔP de su curva."""
    af = louver_area(size)
    v = q / 3600 / af
    curve = cat[f"dp_{direction}"][cat.get("mesh", "B")]
    xs = [x for x, y in zip(cat["v_frontal"], curve) if y is not None]
    ys = [y for y in curve if y is not None]
    if v > xs[-1]:
        return None
    i, j = _seg(xs, max(v, xs[0]))
    t = (max(v, xs[0]) - xs[i]) / (xs[j] - xs[i])
    dp = ys[i] + t * (ys[j] - ys[i])
    src = cat["source"] + f"; como {direction}, Af {af:.3f} m2"
    if v > cat.get("v_max", 99):
        src += f" — AVISO: v frontal {v:.1f} m/s > {cat['v_max']} m/s recomendada"
    return Selection(cat["model"], size, dp, None, None, v, src)


def select(model: str, q: float, size: Optional[str] = None, lwa_max: float = 35.0,
           vk_max: Optional[float] = None, duct_d: Optional[float] = None,
           direction: str = "toma") -> Optional[Selection]:
    """Medida fija (`size`) o la más pequeña que cumple LwA, Vk y, si aplica, el Ø de conducto.

    Persianas (kind = louver): ΔP según velocidad frontal; `direction` = toma | expulsion.
    """
    cat = catalogs()[model]
    if cat.get("kind") == "louver":
        if size:
            return _louver(cat, q, size, direction)
        cands = sorted(((L, H) for L in cat["L"] for H in cat["H"] if L >= H),
                       key=lambda lh: (lh[0] / 1000 - 0.014) * (lh[1] / 1000 - 0.109))
        for L, H in cands:
            sel = _louver(cat, q, f"{L:.0f}x{H:.0f}", direction)
            if sel is not None and "AVISO" not in sel.source:
                return sel
        return None
    if size:
        for g in cat["groups"]:
            if size.replace(" ", "").lower() in [s.lower() for s in g["sizes"]]:
                sel = evaluate(g, q, cat, size)
                ok, why = duct_ok(cat, size, duct_d)
                if sel is not None and not ok:
                    sel.source += f" — AVISO: {why}"
                return sel
        g = special_group(cat, size)
        if g is not None:
            sel = evaluate(g, q, cat, size)
            if sel is not None:
                sel.source += "; " + g["special"]
            return sel
        raise ValueError(f"{size} no está en la tabla de {model}")
    for g in sorted(cat["groups"], key=lambda g: g["q"][-1]):   # de menor a mayor capacidad
        fits = [s for s in g["sizes"] if duct_ok(cat, s, duct_d)[0]]
        if not fits:
            continue
        sel = evaluate(g, q, cat, fits[0])
        if sel is None or (sel.lwa is not None and sel.lwa > lwa_max) or (vk_max and sel.vk is not None and sel.vk > vk_max):
            continue
        others = [s for s in g["sizes"] if s != fits[0]]
        if others:
            sel.source += "; mismos datos para " + ", ".join(others)
        return sel
    return None


def exterior(model: str, size: str):
    """Medida exterior (con marco) de una rejilla, en mm: (L, H). La ficha da L + dL × H + dH
    (``marco`` del catálogo, con su fuente); sin ese dato, la nominal (y ``exterior_note`` lo dice)."""
    L, H = parse_size(size)
    fr = (catalogs().get(model) or {}).get("marco") or {}
    return L + float(fr.get("dL", 0.0)), H + float(fr.get("dH", 0.0))


def exterior_note(model: str) -> str:
    fr = (catalogs().get(model) or {}).get("marco")
    return fr["source"] if fr else f"{model}: la ficha no da el marco; se cuenta la medida nominal (VERIFICAR)"


#: largo máximo de una rejilla lineal de medida especial (HIPÓTESIS de RedAire: VERIFICAR con el fabricante).
#: La ficha de la serie 20 de KOOLAIR no da largo máximo: «bajo demanda pueden fabricarse dimensiones
#: especiales» y, si la aleta pasa de 490 mm, se le añaden refuerzos.
LONG_MAX_MM = 2000.0
LONG_STEP_MM = 50.0


def special_group(cat: dict, size: str) -> Optional[dict]:
    """Datos de una medida especial «más alargada» L×H que no está en la tabla de selección: la de la tabla con el
    MISMO alto H y el mayor largo ≤ L, escalada por el área (a igual velocidad en el área efectiva: mismo vk y ΔP,
    caudal × A/Aref, LwA + 10·log(A/Aref), alcance × √(A/Aref)). HIPÓTESIS de RedAire (la ficha no la da): se marca
    para verificar con el fabricante. None si no hay medida de referencia o pasa de ``LONG_MAX_MM``."""
    try:
        L, H = parse_size(size)
    except ValueError:
        return None
    if L > LONG_MAX_MM + 1e-6 or cat.get("kind") == "louver":
        return None
    best = None
    for g in cat.get("groups", []):
        for sz in g.get("sizes", []):
            if "x" not in sz.lower():
                continue
            try:
                Lr, Hr = parse_size(sz)
            except ValueError:
                continue
            if abs(Hr - H) < 1e-6 and Lr <= L + 1e-6 and (best is None or Lr > best[0]):
                best = (Lr, Hr, sz, g)
    if best is None:
        return None
    Lr, Hr, ref, g = best
    k = (L * H) / (Lr * Hr)
    out = {"q": [q * k for q in g["q"]], "dp": list(g["dp"]), "sizes": [size],
           "special": f"MEDIDA ESPECIAL {size} (HIPÓTESIS: datos de {ref} de la ficha escalados por área × {k:.2f}, a igual "
                      "velocidad; la ficha KOOLAIR admite otras medidas bajo demanda: VERIFICAR con el fabricante)"}
    if g.get("lwa"):
        out["lwa"] = [v + 10.0 * math.log10(k) for v in g["lwa"]]
    if g.get("vk"):
        out["vk"] = list(g["vk"])
    if g.get("x"):
        out["x"] = [v * math.sqrt(k) for v in g["x"]]
    return out


def longer(model: str, q: float, lwa_max: float = 35.0, max_h: Optional[float] = None,
           max_l: Optional[float] = None, vk_max: Optional[float] = None,
           min_ak: Optional[float] = None) -> Optional[Selection]:
    """Regla de Juancar (2026-12-19): si la rejilla no cabe en el alto del conducto, NO se baja a una más pequeña
    (no cumpliría el barrido): se alarga. Parte de la medida de la tabla que cumple caudal, LwA, vk y el área
    efectiva ``min_ak`` (cm²), y toma el mayor alto H de la ficha que cabe con marco en ``max_h``, con el largo
    que da al menos la misma área (en pasos de ``LONG_STEP_MM``), sin pasar de ``max_l`` (con marco) ni de
    ``LONG_MAX_MM``. Medida especial: ver ``special_group``. None si no hay ninguna."""
    cat = catalogs()[model]
    if cat.get("kind") == "louver":
        return None
    heights = sorted({parse_size(sz)[1] for g in cat["groups"] for sz in g["sizes"] if "x" in sz.lower()},
                     reverse=True)
    fr = cat.get("marco") or {}
    dL, dH = float(fr.get("dL", 0.0)), float(fr.get("dH", 0.0))
    for g in sorted(cat["groups"], key=lambda g: g["q"][-1]):
        for sz in g["sizes"]:
            if "x" not in sz.lower():
                continue
            L0, H0 = parse_size(sz)
            sel = evaluate(g, q, cat, sz)
            if sel is None or sel.extrapolated or (sel.lwa is not None and sel.lwa > lwa_max) or \
                    (vk_max and sel.vk is not None and sel.vk > vk_max):
                continue
            ak = effective_area_cm2(model, sz)
            if min_ak and ak is not None and ak < min_ak - 1e-6:
                continue
            for H in heights:
                if max_h is not None and H + dH > max_h + 1e-6:
                    continue
                L = math.ceil(L0 * H0 / H / LONG_STEP_MM) * LONG_STEP_MM
                need = min_ak if min_ak else ak                  # el área efectiva no baja (barrido)
                while need and L <= LONG_MAX_MM + 1e-6 and \
                        (effective_area_cm2(model, f"{L:.0f}x{H:.0f}") or need) < need - 1e-6:
                    L += LONG_STEP_MM
                if L > LONG_MAX_MM + 1e-6 or (max_l is not None and L + dL > max_l + 1e-6):
                    continue
                new = f"{L:.0f}x{H:.0f}"
                try:
                    s2 = select(model, q, new, lwa_max)
                except ValueError:
                    continue
                if s2 is None or (s2.lwa is not None and s2.lwa > lwa_max):
                    continue
                return s2
    return None


def lowest(model: str, size: str, max_h: Optional[float] = None) -> Optional[str]:
    """La medida más baja (y alargada) de la misma fila de la tabla de selección que ``size`` (mismo
    caudal, ΔP, ruido y Ak en la ficha), con alto exterior (marco incluido) ≤ ``max_h`` si se da.
    None si ninguna de la fila cabe."""
    key = size.replace(" ", "").lower()
    for g in (catalogs().get(model) or {}).get("groups", []):
        sizes = [x for x in g.get("sizes", []) if "x" in x.lower()]
        if key not in [x.lower() for x in sizes]:
            continue
        ok = [(exterior(model, x)[1], -exterior(model, x)[0], x) for x in sizes]
        ok = [c for c in ok if max_h is None or c[0] <= max_h + 1e-6]
        return min(ok)[2] if ok else None
    return None


def fit_size(model: str, q: float, lwa_max: float = 35.0, face=None, max_h: Optional[float] = None,
             vk_max: Optional[float] = None, max_l: Optional[float] = None) -> Optional[Selection]:
    """Medida de catálogo que cumple caudal y LwA (sin extrapolar) y cabe en el conducto.

    ``face`` = (ancho, alto) de la cara del conducto donde acaba la rejilla (frontal): vale si
    L×H cabe en ella en cualquiera de los dos sentidos; se elige la de **mayor área** (la que mejor
    encaja, con la menor transformación). ``max_h`` = alto máximo de la rejilla (lateral): se elige
    la de menor capacidad que cumple, como en ``select``. ``max_l`` = largo máximo (lateral, tramo recto
    disponible). ``max_h`` y ``max_l`` se comparan con la medida **exterior, con marco** (``exterior``).
    None si ninguna cabe.
    """
    cat = catalogs()[model]
    if cat.get("kind") == "louver":
        return None
    cands = []
    for g in sorted(cat["groups"], key=lambda g: g["q"][-1]):
        for sz in g["sizes"]:
            try:
                L, H = parse_size(sz)
            except ValueError:
                continue
            sel = evaluate(g, q, cat, sz)
            if sel is None or sel.extrapolated or (sel.lwa is not None and sel.lwa > lwa_max) or \
                    (vk_max and sel.vk is not None and sel.vk > vk_max):
                continue
            if face is not None:
                W, Hd = face
                if not ((L <= W + 1e-6 and H <= Hd + 1e-6) or (L <= Hd + 1e-6 and H <= W + 1e-6)):
                    continue
            Le, He = exterior(model, sz)
            if max_h is not None and He > max_h + 1e-6:
                continue
            if max_l is not None and Le > max_l + 1e-6:
                continue
            cands.append((L * H, sel))
    if not cands:
        return None
    if face is not None:
        return max(cands, key=lambda c: c[0])[1]
    return cands[0][1]


def effective_area_cm2(model: str, size: str) -> Optional[float]:
    """Área efectiva Ak (cm²) de una rejilla de catálogo: media de q / vk de las filas de su tabla de
    selección (la ficha da vk = velocidad en el área efectiva). None si el catálogo no da vk o no
    tiene esa medida. Persianas 210-TA: su área frontal Af."""
    cat = catalogs().get(model)
    if not cat or not size:
        return None
    if cat.get("kind") == "louver":
        try:
            return louver_area(size) * 1e4
        except (ValueError, IndexError):
            return None
    key = size.replace(" ", "").lower()
    groups = list(cat.get("groups", []))
    if not any(key in [x.lower() for x in g["sizes"]] for g in groups):
        sg = special_group(cat, size)
        groups = [sg] if sg is not None else []
    for g in groups:
        if key in [x.lower() for x in g["sizes"]] and g.get("vk"):
            # q (m³/h) / 3,6 = l/s; l/s ÷ m/s = 10⁻³ m² = 10 cm²
            vals = [q / 3.6 / v * 10.0 for q, v in zip(g["q"], g["vk"]) if v]
            return sum(vals) / len(vals) if vals else None
    return None


def parse_size(size: str):
    """'LxH' en mm. Para tamaños por nº (difusores) busca la placa en los catálogos."""
    t = size.lower().replace(" ", "")
    if "x" not in t:
        for cat in catalogs().values():
            for g in cat.get("groups", []):
                if t in [s.lower() for s in g["sizes"]] and g.get("plate"):
                    return parse_size(g["plate"])
        raise ValueError(f"medida sin dimensiones: {size}")
    a, b = t.split("x")
    return float(a), float(b)
