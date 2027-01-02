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
                                     ["Varias redes en la planta: automático por la superficie de la zona que "
                                      "sirve cada red (Voronoi de sus conductos; sin zona, por n.º de rejillas) "
                                      "o manual (caudal de cada red). Dentro de cada red, a partes iguales."]),
        "RedAire_GrilleLayout": (_src("grille_layout", "SRC", "SRC_FACE"),
                                 ["Rejillas a partes iguales de superficie a lo largo del conducto; caudal del "
                                  "conducto por su superficie (criterios RedAire)."]),
        "RedAire_FanRoom": (_src("fan_room", "SRC") + _src("plenum", "SRC_NORMA", "SRC_EXIT", "SRC_AMCA",
                                                          "SRC_AEROVENT", "SRC_ASHRAE", "SRC_N", "SRC_JET"),
                            ["Rojo = choque físico (no cabe), no norma; ámbar = pieza achicada por RedAire al "
                             "dibujarla; el recto libre entre piezas, solo dato.",
                             "Sala-plenum: conducto de entrada n veces más lento que la boca (n = 1,5) y aire en la sala "
                             "≤ 25 % de la velocidad en la boca (criterios RedAire, editables en la sala: NEntrada y "
                             "PctSala), solo aviso. "
                             "v en la sala = Q / sección libre mínima entre el hueco y la boca. Ningún documento "
                             "fija los m³ de la sala."]),
        "RedAire_FireSectors": (_src("sectores", "SRC_T11", "SRC_T12", "SRC_T21", "SRC_ASC", "SRC_T51", "SRC_VEST"),
                                ["Propuesta: la sectorización la fija el proyecto y la valida el técnico.",
                                 "Reconocer trasteros, vestíbulos y puertas por su tamaño y su sitio es criterio RedAire: sale como "
                                 "duda hasta que lo confirmas."]),
        "RedAire_FireDuct": (_src("fire_duct", "SRC_HUMOS", "SRC_PASO", "SRC_FACHADA"),
                             ["Foseado de placa rosa: capas y clasificación del sistema del fabricante (PENDIENTE "
                              "en RedAire). Jeremias SV-FT: datos de su ficha y su memoria técnica. Sentido i→o "
                              "frente a i↔o: dato a confirmar con el fabricante, en ámbar."]),
        "RedAire_GarageZones": (_src("garage", "SRC_3142"),
                                ["Zonas de Voronoi: el área que «barre» cada rejilla (criterio RedAire)."]),
        "RedAire_GarageCO": (_src("gas_detection", "SRC_HS3", "SRC_OCAS", "SRC_UNE", "SRC_ALCO"),
                             ["Reparto en malla de 14,1 m, cobertura con Voronoi (radio 11 m) y cable de bus: "
                              "árbol mínimo por techo + bajadas + 10 % (criterios RedAire)."]),
        "RedAire_GarageCFD": (_src("cfd_case", "SRC_LB", "SRC", "SRC_RETORNO"),
                              ["Rojo < 0,10 m/s, ámbar 0,10-0,25, verde > 0,25 a 1,7 m del suelo; malla de 0,5 m. "
                               "Orientativo: el CTE no pide CFD con conductos y rejillas."]),
        "RedAire_GarageCheck": (_src("garage", "SRC_T22", "SRC_3142", "SRC_SI3", "SRC_T41", "SRC_OCAS_CO",
                                     "SRC_UNE"), []),
        "RedAire_FirePanel": (_src("garage", "SRC_SI3"), []),
        "RedAire_DwRoom": (_src("viviendas", "SRC_T21", "SRC_311"), []),
        "RedAire_DwSetup": (_src("viviendas", "SRC_T21", "SRC_T41", "SRC_COC", "SRC_422", "SRC_EQ", "SRC_SEL",
                                 "SRC_311E", "SRC_311F", "SRC_3112", "SRC_3113", "SRC_44"),
                            ["Selección de bocas y aireadores como la justificación CTE de Siber (simple flujo autorregulable). "
                             "Higrorregulable: tabla de configuraciones del DIT de cada fabricante (Aldes 556R/18, "
                             "Siber 597R/23)."]),
        "RedAire_DwDistribute": (_src("viviendas", "SRC_T21", "SRC_SEL"),
                                 ["El caudal del módulo de la boca, repartido a partes iguales si hay varias."]),
        "RedAire_DwCheck": (_src("viviendas", "SRC_T21", "SRC_T41", "SRC_422", "SRC_COC", "SRC_EQ", "SRC_311E",
                                 "SRC_311F", "SRC_3112", "SRC_3113", "SRC_44"),
                            ["Condiciones de obra sin indicar: PENDIENTE (no se suponen). Ventana en baños y aseos: "
                             "4.4 solo si se indica (criterio RedAire: 3.1.1-2 no la exige)."]),
        "RedAire_Room": (_src("locales", "SRC_T22", "SRC_HS31"),
                         ["Área = la del contorno dibujado (cara interior de los muros); manda la superficie útil "
                          "escrita si la hay.", "Aviso si el contorno se cruza, si mide menos de 1 m² o si es muy "
                          "estrecho (criterio RedAire)."]),
        "RedAire_RoomSetup": (_src("locales", "SRC_T22", "SRC_TRA", "SRC_RES", "SRC_HS31", "SRC_548", "SRC_23500",
                                   "SRC_SI"), ["CT natural: Sr = P/(0,24·K·√(h·ΔT³)), K 0,40 y h 2 m por defecto."]),
        "RedAire_RoomVent": (_src("locales", "SRC_T41", "SRC_RES", "SRC_TRA", "SRC_CT_NAT", "SRC_V60"),
                             ["Rejillas a 30 cm del suelo y del techo; en locales sin criterio en la tabla 4.1, 4·q por "
                              "analogía (criterio RedAire, VERIFICAR con su reglamento)."]),
        "RedAire_RoomDistribute": (_src("locales", "SRC_T22", "SRC_T41"),
                                   ["Reparto a partes iguales entre las rejillas de extracción del local, "
                                    "redondeado a 10 m³/h por arriba."]),
        "RedAire_RoomCheck": (_src("locales", "SRC_T22", "SRC_RES", "SRC_TRA", "SRC_HS31", "SRC_SI", "SRC_SI3",
                                   "SRC_HR"), ["Las filas NOTA informan y no cambian el resultado."]),
        "RedAire_GymSetup": (_src("gimnasio", "SRC_CO2", "SRC_SERV", "SRC_VEST"),
                             ["Actividad (met) y m² por persona de cada sala: HIPÓTESIS, se cambian en la configuración "
                              "(gimnasio) o escribiendo las personas."]),
        "RedAire_ArqLocales": ([], ["Donde una sala está abierta a otra se cierra con una línea (pasos de hasta 10 m, criterio RedAire): "
                                    "mira en la vista por dónde.", "La altura libre y la altura bajo vigas o cerchas las escribe el "
                                    "técnico: una planta 2D no las dice."]),
        "RedAire_TrazarLocal": (_src("gimnasio", "SRC_TRAZADO"),
                                ["Caudal por rejilla y ancho de partida: HIPÓTESIS (gimnasio.* de la configuración); las medidas "
                                 "las pone el cálculo.", "Es una propuesta: avisa si toca una viga o cercha del modelo, pero no la esquiva; no dibuja la "
                                 "toma ni la expulsión."]),
        "RedAire_GymCheck": (_src("gimnasio", "SRC_CO2", "SRC_SERV", "SRC_TRAZADO"),
                             ["Las reglas de trazado dan REVISAR, nunca NO CUMPLE: decide el técnico.",
                              "Salidas a la calle: solo las ordenanzas leídas (hoy, Torrejón de Ardoz); el resto, PENDIENTE."]),
        "RedAire_Structure": (_src("structure", "SRC_SUA"),
                              ["Salto bajo viga: 300 mm antes y después, holgura 50 mm (criterio RedAire)."]),
        "RedAire_RoofRiser": (_src("riser", "SRC_ROOF", "SRC_SHAFT"),
                              ["Cubierta = suelo de la planta más alta + su altura libre + 300 mm de forjado; la "
                               "altura de la boca de 3.2.1.5 (híbrida) se aplica también a la mecánica (criterio "
                               "RedAire). Solo ve las tomas dibujadas: ventanas y terrazas, en el plano."]),
        "RedAire_Riser": ([], ["Se engancha a un conducto de la misma cota (±300 mm) a menos de 400 mm en planta, "
                               "o a su final si está a menos de 600 mm."]),
        "RedAire_CopyArea": ([], ["Se coge con la red cada rejilla o equipo a menos de 600 mm en planta (y 1,5 m en "
                                  "altura) de sus conductos. En otra planta conserva la altura sobre el suelo."]),
        "RedAire_LockSize": ([], ["Con una cota bloqueada, la otra sale del dimensionado de la red (velocidad o "
                                  "pérdida unitaria y relación de aspecto máxima)."]),
        "RedAire_Simulate": ([], ["Cada elemento como resistencia cuadrática ΔP = R·Q² con su ΔP y su caudal de "
                                  "proyecto; ramas en paralelo según 1/√R; punto de trabajo = corte de la curva del "
                                  "ventilador con la red completa (criterio RedAire, método clásico de redes en árbol).",
                                  "Tolerancia por rejilla ±10 % del caudal de proyecto (criterio RedAire: VERIFICAR con "
                                  "la que pida la recepción)."]),
        "RedAire_Thermal": ([], ["RITE IT 1.2.4.2.1.1: pérdidas térmicas de las conducciones ≤ 4 % de la potencia "
                                 "transportada; IT 1.2.4.2.2: con más de 70 kW, no perder más que con los espesores "
                                 "mínimos (30 mm interior, 50 mm exterior a λ 0,040).",
                                 "Pared: convección interior (Dittus-Boelter), aislante (cilíndrica en circular; plana "
                                 "con perímetro medio en rectangular, Guía IDAE de aislamiento) y superficie exterior "
                                 "(h = 1,74·ΔT^(1/3) + radiación; al exterior 25 W/m²K, Rse 0,04 del CTE).",
                                 "Condensación: superficie por debajo del punto de rocío del ambiente (Magnus)."]),
        "RedAire_Noise": ([], ["Límites: RD 1367/2007, anexo III tablas B1 (exterior) y B2 (colindantes) y anexo II "
                               "tabla B (interior), a los que remite el DB-HR.",
                               "Exterior: Lp = Lw − 20·lg r − 11 + D_c (ISO 9613-2), sin absorción ni pantallas. "
                               "Local: Lp = Lw + 10·lg(Q/4πr² + 4/R); Q por bandas: VDI 2081-1:2022 ec. 46 y tabla 15.",
                               "Espectro del ventilador: ficha EasyVent; sin ficha del modelo, nivel específico "
                               "medio de la serie (ESTIMADO).",
                               "Por el conducto: UNE-EN 12354-5:2024, 6.2.2.2 y anexo E (silenciadores, reparto en "
                               "derivaciones, reflexión final E.4); codos: UFC 3-450-01 tabla 7-6; tramos rectos 0 dB.",
                               "Absorción del local: UNE-EN 12354-6:2004, tablas B.1 (materiales), C.1 (personas) "
                               "y 1 (aire)."]),
        "RedAire_AlignFloors": ([], ["Reconocimiento (no son exigencias, criterio RedAire): pilar de 0,15-2,00 m de lado; un "
                                     "pilar casa si su centro queda a menos de 150 mm (cambian de medida entre plantas) y "
                                     "«cuadra» a menos de 25 mm. Clara: al menos 4 pilares y el 30 % de los del plano que "
                                     "menos tiene, sin otra colocación parecida.",
                                     "Si los ascensores piden mover el plano más de 50 mm respecto a los pilares, se avisa y "
                                     "elige el técnico. Las vigas no se usan y un plano en espejo no se reconoce."]),
        "RedAire_ReadPlan": ([], ["Rol de cada capa propuesto por su nombre (español e inglés, AIA) o por lo que "
                                  "contiene; siempre lo confirma el técnico (criterio RedAire)."]),
        "RedAire_CountParking": ([], ["Reconocimiento (no son exigencias): coche o plaza de 1,5-3,6 × 3,5-6,0 m, "
                                      "rayas de 4,0-6,0 m separadas 2,0-3,6 m; una plaza vista por dos vías cuenta "
                                      "una vez (criterio RedAire). El número lo confirma el técnico."]),
        "RedAire_DwFromPlan": (_src("viviendas", "SRC_T21"),
                               ["Contorno del local desde muros, pilares, puertas y ventanas; la puerta abierta se "
                                "cierra por su hoja (criterio RedAire)."]),
        "RedAire_Silencer": ([], ["ΔP de la ficha del fabricante al caudal (S&P SIL-CZ / SIL-CZO)."]),
        "RedAire_Calculate": ([], ["Pérdidas de las piezas con las tablas SMACNA; pantalón: K de la Y como "
                                   "HIPÓTESIS."]),
    }
    return n.get(command, ([], []))


def name_variants(name: str) -> List[str]:
    """Formas de buscar una herramienta en la hoja: «Organizador (plantas…)» → «Organizador»; «Colocar ventilador /
    UTA» → «Colocar ventilador»; «Sectorización: compuertas» → «Sectorización»; sin «…»."""
    import re
    n = (name or "").replace("…", "").strip()
    out = [n]
    for cut in (r"\s*\(.*$", r"\s*/.*$", r"\s*:.*$"):
        v = re.sub(cut, "", n).strip()
        if v and v not in out and len(v) >= 6:
            out.append(v)
    return out


def _paragraphs(md: str):
    """[(título de la sección ##, párrafo)] de la hoja (un párrafo nuevo en cada línea en blanco o «**»)."""
    paras, cur, head = [], [], ""
    for ln in md.splitlines():
        st = ln.strip()
        if not st or st.startswith("#") or st.startswith("**") or st.startswith("|"):
            if cur:
                paras.append((head, "\n".join(cur)))
            if st.startswith("#"):
                head = st.lstrip("#").strip()
            cur = [] if (not st or st.startswith("#") or st.startswith("|")) else [ln]
            continue
        cur.append(ln)
    if cur:
        paras.append((head, "\n".join(cur)))
    return paras


def sheet_paragraphs(md: str, *names: str, limit: int = 3) -> List[str]:
    """Párrafos de la hoja de ayuda que hablan de la herramienta: los que la nombran en negrita (**Nombre**),
    si no los de la sección que la lleva en el título, y si no los que la nombran sin negrita. Se prueba con el
    nombre entero y con sus formas cortas (``name_variants``)."""
    paras = _paragraphs(md)
    keys = []
    for n in names:
        keys += [k.lower() for k in name_variants(n) if k]
    for k in keys:
        bold = [p for _h, p in paras if f"**{k}" in p.lower()]
        if bold:
            return bold[:limit]
        sec = [p for h, p in paras if h.lower().startswith(k)]
        if sec:
            return sec[:limit]
    for k in keys:
        plain = [p for _h, p in paras if k in p.lower()]
        if plain:
            return plain[:limit]
    return []


def topics(md: str) -> List[Tuple[str, str]]:
    """Secciones «## …» de la hoja de ayuda: (título, texto). Son los temas que no son un botón (deshacer,
    numeración, catálogos, garaje…) y salen en la ventana «?» y en su buscador."""
    out, head, cur = [], None, []
    for ln in md.splitlines():
        if ln.startswith("## "):
            if head:
                out.append((head, "\n".join(cur).strip()))
            head, cur = ln[3:].strip(), []
        elif head is not None:
            cur.append(ln)
    if head:
        out.append((head, "\n".join(cur).strip()))
    return out


def news(changelog_md: str, n: int = 6) -> str:
    """Las últimas ``n`` versiones del CHANGELOG: «Novedades» en la ventana «?» (siempre al día con la versión)."""
    parts = changelog_md.split("\n## ")
    return "## Novedades\n\n" + "\n\n".join("### " + p.strip() for p in parts[1:n + 1])


def _norm(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def find_topics(md: str, text: str) -> List[str]:
    """Títulos de los temas de la hoja que contienen todas las palabras buscadas."""
    words = _norm(text).split()
    return [h for h, body in topics(md) if all(w in _norm(h + " " + body) for w in words)]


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
