# SPDX-License-Identifier: GPL-3.0-or-later
"""Biblioteca propia de rejillas y ventiladores (como las bibliotecas de EasyDuct).

Vive fuera del programa, en la carpeta de usuario (``<datos de FreeCAD>/RedAire/biblioteca``), para que las
actualizaciones no la borren:

* ``rejillas/<modelo>.json``: un catálogo de terminal con el mismo formato que los de serie
  (``redaire/catalogs/*.json``), hecho a partir de lo que da cualquier ficha: por medida, el área efectiva Ak,
  el caudal mínimo y máximo, la ΔP (a caudal máximo y, si se tiene, a caudal mínimo) y, si los da, LwA y alcance.
* ``ventiladores/<familia>.json``: una familia de ventiladores con sus modelos y una o varias curvas
  caudal-presión estática por modelo (velocidades, frecuencias, ángulos…). Si la familia se llama como una de serie
  (p. ej. «S&P CHAT»), sus modelos se suman a ella y, si un modelo se llama igual, **su curva sustituye a la de
  serie** (para meter la de tu ficha del selector).

Sin FreeCAD: la carpeta la fija ``set_dir`` (lo hace la interfaz al arrancar) o la variable REDAIRE_BIBLIOTECA.
Modelo de una rejilla a partir de dos puntos de la ficha (q mín y q máx):
  ΔP ∝ Q² si no se da la ΔP a caudal mínimo; Vk = Q / Ak; LwA +50·log(Q) (como en las tablas de los fabricantes);
  alcance ∝ Q.
"""
from __future__ import annotations

import json
import math
import os
import re
from typing import Dict, List, Optional, Sequence, Tuple

ENV = "REDAIRE_BIBLIOTECA"
_DIR: List[Optional[str]] = [None]
GRILLE_TYPES = ["rejilla", "rejilla para conducto circular", "difusor rotacional", "difusor lineal", "boca"]
SYSTEMS = {"impulsion": "Impulsión", "retorno": "Retorno o extracción", "": "Las dos"}
TEMPERATURES = ["-", "200ºC/2h", "300ºC/2h", "400ºC/2h", "300ºC/2h - 400ºC/2h"]
SOURCE_TAG = "Biblioteca propia"


# ------------------------------------------------------------------ carpeta
def set_dir(path: Optional[str]) -> None:
    _DIR[0] = path
    reload()


def base_dir() -> Optional[str]:
    return os.environ.get(ENV) or _DIR[0]


def sub_dir(kind: str, create: bool = False) -> Optional[str]:
    """Carpeta de ``rejillas`` o ``ventiladores`` (None si no hay biblioteca)."""
    b = base_dir()
    if not b:
        return None
    d = os.path.join(b, kind)
    if create:
        os.makedirs(d, exist_ok=True)
    return d


def files(kind: str) -> List[str]:
    d = sub_dir(kind)
    if not d or not os.path.isdir(d):
        return []
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.lower().endswith(".json")]


def read(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def reload() -> None:
    """Vuelve a leer los catálogos (de serie y propios) la próxima vez que se pidan."""
    from . import equipment, terminals
    terminals._CACHE.clear()
    equipment._CACHE.clear()


def slug(name: str) -> str:
    s = re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_")
    return s or "modelo"


def _write(kind: str, name: str, data: dict) -> str:
    path = os.path.join(sub_dir(kind, create=True), slug(name) + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    reload()
    return path


# ------------------------------------------------------------------ tablas pegadas
def number(s) -> Optional[float]:
    """'1.234,5' / '1234.5' / '1 234' / '' → float o None."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    t = str(s).strip().replace(" ", "").replace(" ", "")
    if not t:
        return None
    if "," in t and "." in t:                       # 1.234,5 (es) o 1,234.5 (en)
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", t):     # 13.900 = trece mil novecientos
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def parse_table(text: str) -> List[List[str]]:
    """Filas de un texto pegado de Excel o de un PDF: columnas por tabulador, «;» o espacios."""
    rows = []
    for ln in (text or "").splitlines():
        if not ln.strip():
            continue
        if "\t" in ln:
            cells = ln.split("\t")
        elif ";" in ln:
            cells = ln.split(";")
        else:
            cells = ln.split()
        rows.append([c.strip() for c in cells])
    return rows


# ------------------------------------------------------------------ rejillas
GRILLE_COLS = [("medida", "Medida (LxH mm)"), ("ak", "Área efectiva Ak (cm²)"), ("qmin", "Caudal mín (m³/h)"),
               ("qmax", "Caudal máx (m³/h)"), ("dpmax", "ΔP a caudal máx (Pa)"), ("dpmin", "ΔP a caudal mín (Pa) *"),
               ("lwa", "LwA a caudal máx (dB(A)) *"), ("x", "Alcance a caudal máx (m) *")]


def size_ok(s: str) -> bool:
    return bool(re.fullmatch(r"\s*\d+(\.\d+)?\s*[xX×]\s*\d+(\.\d+)?\s*", s or ""))


def norm_size(s: str) -> str:
    a, b = re.split(r"[xX×]", s.replace(" ", ""))
    return f"{float(a):g}x{float(b):g}"


def check_grille(name: str, rows: Sequence[dict], builtin: Sequence[str] = ()) -> Tuple[List[str], List[str]]:
    """(errores, avisos) de una rejilla antes de guardarla."""
    err, warn = [], []
    if not (name or "").strip():
        err.append("Falta el nombre del modelo (fabricante y serie, p. ej. «S&P GRILLE-X»).")
    elif name.strip() in builtin:
        err.append(f"«{name}» ya es un modelo de serie de RedAire: ponle otro nombre.")
    if not rows:
        err.append("Falta al menos una medida en la tabla.")
    seen = set()
    for k, r in enumerate(rows, 1):
        m = str(r.get("medida") or "")
        if not size_ok(m):
            err.append(f"Fila {k}: la medida «{m}» debe ser LxH en mm (p. ej. 400x150).")
            continue
        key = norm_size(m)
        if key in seen:
            err.append(f"Fila {k}: la medida {key} está repetida.")
        seen.add(key)
        for c, label in (("ak", "el área efectiva"), ("qmin", "el caudal mínimo"), ("qmax", "el caudal máximo"),
                         ("dpmax", "la ΔP a caudal máximo")):
            if not r.get(c) or r[c] <= 0:
                err.append(f"Fila {k} ({key}): falta {label}.")
        if r.get("qmin") and r.get("qmax") and r["qmin"] >= r["qmax"]:
            err.append(f"Fila {k} ({key}): el caudal mínimo debe ser menor que el máximo.")
        if r.get("ak") and r.get("qmax"):
            L, H = (float(v) for v in key.split("x"))
            if r["ak"] > L * H / 100.0 * 1.001:
                err.append(f"Fila {k} ({key}): el área efectiva ({r['ak']:g} cm²) no cabe en la medida "
                           f"({L * H / 100:g} cm²). ¿Está en cm²?")
            vk = r["qmax"] / 3600 / (r["ak"] / 1e4)
            if vk > 12:
                warn.append(f"Fila {k} ({key}): a caudal máximo sale Vk = {vk:.1f} m/s, muy alta. Revisa Ak y caudal.")
        if r.get("dpmin") and r.get("dpmax") and r["dpmin"] > r["dpmax"]:
            err.append(f"Fila {k} ({key}): la ΔP a caudal mínimo no puede ser mayor que a caudal máximo.")
        if not r.get("lwa"):
            warn.append(f"Fila {k} ({key}): sin LwA, RedAire no podrá elegir la medida por ruido.")
    return err, warn


def grille_catalog(name: str, tipo: str, system: str, source: str, rows: Sequence[dict], notes: str = "") -> dict:
    """Catálogo de terminal (formato de serie) a partir de la tabla de la ficha."""
    groups = []
    for r in sorted(rows, key=lambda r: r["qmax"]):
        q0, q1 = float(r["qmin"]), float(r["qmax"])
        ak = float(r["ak"]) / 1e4                                   # m²
        dp1 = float(r["dpmax"])
        dp0 = float(r["dpmin"]) if r.get("dpmin") else dp1 * (q0 / q1) ** 2
        g = {"sizes": [norm_size(str(r["medida"]))], "q": [q0, q1], "dp": [round(dp0, 2), dp1],
             "vk": [round(q0 / 3600 / ak, 2), round(q1 / 3600 / ak, 2)]}
        if r.get("lwa"):
            lw = float(r["lwa"])
            g["lwa"] = [round(lw - 50 * math.log10(q1 / q0), 1), lw]
        if r.get("x"):
            g["x"] = [round(float(r["x"]) * q0 / q1, 2), float(r["x"])]
        if tipo.startswith("difusor") or tipo == "boca":
            g["plate"] = g["sizes"][0]
        groups.append(g)
    return {"model": name.strip(), "type": tipo, "system": system, "user": True,
            "source": f"{SOURCE_TAG}: {source.strip() or 'ficha del fabricante'}",
            "notes": (notes.strip() + " " if notes.strip() else "") +
                     "Dos puntos por medida (caudal mín y máx); ΔP ∝ Q² entre ellos si no se dio la del mínimo.",
            "rows": [dict(r) for r in rows], "groups": groups}


def save_grille(cat: dict) -> str:
    return _write("rejillas", cat["model"], cat)


def grille_rows(cat: dict) -> List[dict]:
    """Filas de la tabla del editor: las guardadas o, en un catálogo de serie, sacadas de sus grupos."""
    if cat.get("rows"):
        return [dict(r) for r in cat["rows"]]
    out = []
    for g in cat.get("groups", []):
        q, dp = g.get("q", []), g.get("dp", [])
        if len(q) < 2:
            continue
        vk = g.get("vk") or []
        for s in g.get("sizes", []):
            ak = None
            if vk and vk[-1]:
                ak = round(q[-1] / 3600 / vk[-1] * 1e4, 1)
            elif size_ok(s):
                ak = None
            out.append({"medida": s if size_ok(s) else (g.get("plate") or s), "ak": ak, "qmin": q[0], "qmax": q[-1],
                        "dpmax": dp[-1] if dp else None, "dpmin": dp[0] if dp else None,
                        "lwa": (g.get("lwa") or [None])[-1], "x": (g.get("x") or [None])[-1]})
    return out


# ------------------------------------------------------------------ ventiladores
def check_curve(name: str, pts: Sequence[Sequence[float]]) -> Tuple[List[str], List[str]]:
    err, warn = [], []
    if len(pts) < 3:
        err.append(f"Curva «{name}»: hacen falta al menos 3 puntos (caudal, presión).")
        return err, warn
    qs = [p[0] for p in pts]
    if any(b <= a for a, b in zip(qs, qs[1:])):
        err.append(f"Curva «{name}»: los caudales deben ir de menor a mayor y sin repetirse.")
    if any(p[1] < 0 for p in pts):
        err.append(f"Curva «{name}»: hay presiones negativas.")
    ps = [p[1] for p in pts]
    if ps[-1] > ps[0]:
        warn.append(f"Curva «{name}»: la presión sube con el caudal. ¿Están las columnas al revés?")
    if max(qs) < 50:
        warn.append(f"Curva «{name}»: caudales muy pequeños. ¿Están en m³/s? RedAire usa m³/h.")
    return err, warn


def fan_model(curves: Dict[str, Sequence[Sequence[float]]], motor_kw: Optional[float] = None,
              temperature: str = "-", diameter_mm: Optional[float] = None, rpm: Optional[float] = None,
              note: str = "", source: str = "") -> dict:
    """Modelo de ventilador (formato de serie, ajuste por curvas): las curvas, de la que da menos presión a la que
    da más (así «auto» elige la menor que cumple)."""
    order = sorted(curves, key=lambda k: max(p for _q, p in curves[k]))
    md = {"user": True, "temperature": temperature or "-",
          "settings": {k: [[float(q), float(p)] for q, p in sorted(curves[k])] for k in order},
          "note": ("Curva de la biblioteca propia" + (f" ({source.strip()})" if source.strip() else "")
                   + (". " + note.strip() if note.strip() else "."))}
    if motor_kw:
        md["motor_kw"] = {k: float(motor_kw) for k in order}
    if diameter_mm:
        md["diameter_mm"] = float(diameter_mm)
    if rpm:
        md["rpm_50hz"] = float(rpm)
    return md


def user_family_file(family: str) -> str:
    return os.path.join(sub_dir("ventiladores", create=True), slug(family) + ".json")


def save_fan(family: str, model: str, md: dict, source: str = "") -> str:
    """Añade (o sustituye) el modelo en la familia de la biblioteca propia."""
    path = user_family_file(family)
    data = read(path) if os.path.exists(path) else {
        "family": family.strip(), "kind": "ventilador", "adjust": "speed", "user": True,
        "source": f"{SOURCE_TAG}: {source.strip() or 'fichas del fabricante'}",
        "curve_basis": "Presión estática a cada ajuste (velocidad, frecuencia o ángulo), de la ficha", "models": {}}
    data["models"][model.strip()] = md
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    reload()
    return path


def check_fan(family: str, model: str, builtin_families: Dict[str, dict]) -> Tuple[List[str], List[str]]:
    err, warn = [], []
    if not (family or "").strip():
        err.append("Falta la familia (fabricante y serie, p. ej. «Sodeca CJBD» o «S&P CHAT»).")
    if not (model or "").strip():
        err.append("Falta el nombre del modelo.")
    fam = builtin_families.get((family or "").strip())
    if fam is not None and fam.get("adjust") == "rpm":
        err.append(f"«{family}» es una familia de serie que se ajusta por rpm: ponle otro nombre a tu familia.")
    elif fam is not None and model.strip() in fam.get("models", {}):
        warn.append(f"«{model}» ya está en la serie {family}: tu curva SUSTITUIRÁ a la de serie.")
    elif fam is not None:
        warn.append(f"Se añadirá a la serie {family} de RedAire.")
    return err, warn


def delete(kind: str, name: str, model: Optional[str] = None) -> bool:
    """Borra una rejilla (name = modelo) o un modelo de ventilador (name = familia, model)."""
    if kind == "rejillas":
        for p in files("rejillas"):
            if read(p).get("model") == name:
                os.remove(p)
                reload()
                return True
        return False
    path = user_family_file(name)
    if not os.path.exists(path):
        return False
    data = read(path)
    if model is None or model not in data.get("models", {}):
        return False
    data["models"].pop(model)
    if data["models"]:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    else:
        os.remove(path)
    reload()
    return True


def export(kind: str, name: str, path: str, model: Optional[str] = None) -> str:
    """Guarda en ``path`` una rejilla o un modelo de ventilador (con su familia) para pasarlo a otro ordenador."""
    if kind == "rejillas":
        data = next(read(p) for p in files("rejillas") if read(p).get("model") == name)
    else:
        data = read(user_family_file(name))
        if model is not None:
            data = dict(data, models={model: data["models"][model]})
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return path


def import_file(path: str, builtin_models: Sequence[str] = ()) -> Tuple[str, List[str]]:
    """Mete en la biblioteca un JSON exportado (o un catálogo de RedAire). Devuelve (tipo, nombres)."""
    data = read(path)
    if "groups" in data and "model" in data:
        if data["model"] in builtin_models:
            raise ValueError(f"«{data['model']}» ya es un modelo de serie de RedAire")
        data["user"] = True
        save_grille(data)
        return "rejillas", [data["model"]]
    if "models" in data and "family" in data:
        if data.get("adjust") == "rpm":
            raise ValueError("las familias por rpm no se pueden importar (usa curvas por ajuste)")
        names = []
        for m, md in data["models"].items():
            if "settings" not in md:
                continue
            md = dict(md, user=True)
            save_fan(data["family"], m, md, data.get("source", ""))
            names.append(m)
        if not names:
            raise ValueError("el archivo no trae curvas por ajuste")
        return "ventiladores", names
    raise ValueError("no es una rejilla ni un ventilador de RedAire")
