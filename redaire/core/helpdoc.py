# SPDX-License-Identifier: GPL-3.0-or-later
"""Fichas de ayuda «?» de cada herramienta de RedAire, en español y sin salir del programa.

Sin FreeCAD (se prueba sin pantalla). Cada ficha se monta con lo que ya está en el código, para que no se
desfase de él:

- **Qué hace**: el tooltip del comando y su docstring;
- **Cómo se usa**: el paso del panel «Pasos» que lo usa (``core/guide.py``), si lo hay;
- **Dónde está**: barras de herramientas y atajo de teclado;
- **Normativa y criterios**: las fuentes que cita el cálculo (constantes ``SRC_*`` de cada módulo) y lo que es
  criterio propio de RedAire;
- **En la hoja de ayuda**: los párrafos de HOJA_AYUDA.md que hablan de esa herramienta.

Solo se citan apartados y valores de las normas (las UNE y el Libro Blanco tienen derechos de autor).
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple


def _src(module: str, *names: str) -> List[str]:
    """Constantes SRC_* de un módulo de core (las que existan)."""
    import importlib
    try:
        m = importlib.import_module(f"redaire.core.{module}")
    except Exception:
        try:
            m = importlib.import_module(f"{__package__}.{module}")
        except Exception:
            return []
    return [getattr(m, n) for n in names if isinstance(getattr(m, n, None), str)]


#: normativa y criterios por comando: (fuentes de normas, criterios propios de RedAire)
def norms(command: str) -> Tuple[List[str], List[str]]:
    n: Dict[str, Tuple[List[str], List[str]]] = {
        "RedAire_GarageSetup": (_src("garage", "SRC_T22", "SRC_3142", "SRC_SI3"),
                                ["Caudal por planta según CriterioCaudal (auto: el SI con control de humo)."]),
        "RedAire_GarageArea": (_src("garage", "SRC_3142"), ["El área de la zona pasa a SuperficieUtil."]),
        "RedAire_GarageExtractor": (_src("garage", "SRC_SI3", "SRC_UNE"),
                                    ["Clase de humos por defecto F300 (CTE); F400 solo si se aplica la UNE."]),
        "RedAire_GarageImpulsor": (_src("garage", "SRC_SI3", "SRC_UNE"),
                                   ["Fuera de la zona de riesgo, la UNE no exige clase de humos."]),
        "RedAire_GarageNatural": (_src("garage", "SRC_T41", "SRC_ADM_NAT"), []),
        "RedAire_GarageDistribute": (_src("garage", "SRC_T22", "SRC_SI3", "SRC_REBT", "SRC_OCAS"),
                                     ["Reparto a partes iguales entre las rejillas de extracción de la planta."]),
        "RedAire_GarageZones": (_src("garage", "SRC_3142"),
                                ["Zonas de Voronoi: el área que «barre» cada rejilla (criterio RedAire)."]),
        "RedAire_GarageCO": (_src("gas_detection", "SRC_HS3", "SRC_OCAS", "SRC_UNE", "SRC_ALCO"),
                             ["Reparto en malla de 14,1 m, cobertura con Voronoi (radio 11 m) y cable de bus: "
                              "árbol mínimo por techo + bajadas + 10 % (criterios RedAire)."]),
        "RedAire_GarageCFD": (_src("cfd_case", "SRC_LB", "SRC"),
                              ["Rojo < 0,10 m/s, ámbar 0,10-0,25, verde > 0,25 a 1,7 m del suelo; malla de 0,5 m. "
                               "Orientativo: el CTE no pide CFD con conductos y rejillas."]),
        "RedAire_GarageCheck": (_src("garage", "SRC_T22", "SRC_3142", "SRC_SI3", "SRC_T41", "SRC_OCAS_CO",
                                     "SRC_UNE"), []),
        "RedAire_FirePanel": (_src("garage", "SRC_SI3"), []),
        "RedAire_Structure": (_src("structure", "SRC_SUA"),
                              ["Salto bajo viga: 300 mm antes y después, holgura 50 mm (criterio RedAire)."]),
        "RedAire_Riser": ([], ["Se engancha a un conducto de la misma cota (±300 mm) a menos de 400 mm en planta, "
                               "o a su final si está a menos de 600 mm."]),
        "RedAire_CopyArea": ([], ["Se coge con la red cada rejilla o equipo a menos de 600 mm en planta (y 1,5 m en "
                                  "altura) de sus conductos. En otra planta conserva la altura sobre el suelo."]),
        "RedAire_Silencer": ([], ["ΔP de la ficha del fabricante al caudal (S&P SIL-CZ / SIL-CZO)."]),
        "RedAire_Calculate": ([], ["Pérdidas de las piezas con las tablas SMACNA; pantalón: K de la Y como "
                                   "HIPÓTESIS."]),
    }
    return n.get(command, ([], []))


def sheet_paragraphs(md: str, *names: str, limit: int = 3) -> List[str]:
    """Párrafos de la hoja de ayuda que hablan de la herramienta: los que la nombran en negrita (**Nombre**)
    o, si no hay, los que la nombran sin negrita."""
    paras, cur = [], []
    for ln in md.splitlines():
        st = ln.strip()
        if not st or st.startswith("#") or st.startswith("**") or st.startswith("|"):
            if cur:
                paras.append("\n".join(cur))
            cur = [] if (not st or st.startswith("#") or st.startswith("|")) else [ln]
            continue
        cur.append(ln)
    if cur:
        paras.append("\n".join(cur))
    keys = [n.strip().lower() for n in names if n and n.strip()]
    bold = [p for p in paras if any(f"**{k}" in p.lower() for k in keys)]
    if bold:
        return bold[:limit]
    plain = [p for p in paras if any(k in p.lower() for k in keys)]
    return plain[:limit]


def _steps(command: str, steps: Iterable) -> List[str]:
    return [f"**{s.title}**{' (opcional)' if s.optional else ''}: {s.help}" for s in steps if s.command == command]


def card(command: str, menu: str, tip: str, doc: str = "", accel: str = "",
         toolbars: Sequence[str] = (), sheet_md: str = "", steps: Iterable = ()) -> str:
    """Ficha de ayuda en markdown."""
    out = [f"## {menu or command}"]
    out.append("### Qué hace")
    out.append(tip or "(sin descripción)")
    d = " ".join((doc or "").split())
    if d and d.lower().rstrip(".") not in (tip or "").lower():
        out.append(f"\n{d}")
    st = _steps(command, steps)
    if st:
        out.append("### Cómo se usa (panel Pasos)")
        out += [f"- {s}" for s in st]
    where = []
    if toolbars:
        where.append("Barra " + ", ".join(f"«{t.replace('RedAire · ', '')}»" for t in toolbars))
    if accel:
        where.append(f"atajo {accel}")
    if where:
        out.append("### Dónde está")
        out.append("; ".join(where) + ".")
    src, crit = norms(command)
    if src or crit:
        out.append("### Normativa y criterios")
        out += [f"- {s}" for s in src]
        out += [f"- Criterio RedAire: {c}" for c in crit]
    paras = sheet_paragraphs(sheet_md, menu)
    if paras:
        out.append("### En la hoja de ayuda")
        out += paras
    return "\n\n".join(out)


def find(commands: Dict[str, Tuple[str, str]], text: str) -> List[str]:
    """Comandos cuyo nombre o descripción contienen todas las palabras buscadas (sin tildes ni mayúsculas).
    ``commands``: nombre → (menú, tooltip)."""
    def norm(s):
        import unicodedata
        return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")
    words = norm(text).split()
    return [c for c, (m, t) in commands.items() if all(w in norm(f"{m} {t} {c}") for w in words)]


def resolve(action_name: str, action_text: str, commands: Dict[str, Tuple[str, str]]) -> Optional[str]:
    """Comando de RedAire de un botón: por el nombre de su acción (FreeCAD le pone el del comando) o, si no,
    por su texto de menú."""
    if action_name in commands:
        return action_name
    t = (action_text or "").replace("&", "").strip().lower()
    for c, (m, _tip) in commands.items():
        if m and m.lower() == t:
            return c
    return None
