# SPDX-License-Identifier: GPL-3.0-or-later
"""Plano conjunto de una planta: la arquitectura en gris y encima las instalaciones de todos los sistemas. Sin FreeCAD.

Cada banco (RedAire, RedAgua…) da sus :class:`Sistema`: nombre, color y lo que se dibuja, en mm de modelo. Aquí se reparten los
colores para que no haya dos iguales, se colocan los rótulos sin pisarse y salen dos archivos con lo mismo:

* ``lamina`` → :class:`sheet.Sheet` a escala, con cajetín y leyenda de colores (la escribe ``pdf_out.write``);
* ``escribe_dxf`` → DXF R12 en mm y en las coordenadas del plano de arquitectura, con ese plano ya dentro: sus capas, con ``ARQ_``
  delante y en gris; cada sistema, en su capa. El archivo del arquitecto no se toca.

Criterios de dibujo (no son norma): tres tonos de gris; rótulos de 2,5 mm en papel; un rótulo que no cabe sin pisar a otro no se
pone, y se cuenta en los avisos. El color del DXF es el índice de AutoCAD (ACI) más parecido al del PDF.
"""
from __future__ import annotations

import datetime as _dt
import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import dxf_out, sheet

Pt = Tuple[float, float]
RGB = Tuple[float, float, float]
P = sheet.Prim

#: tono del gris: nombre, color ACI del DXF y gris del PDF (0 negro, 1 blanco). El medio es el de la plantilla en pantalla
TONOS: Dict[str, Tuple[str, int, float]] = {"claro": ("Claro", 254, 0.76), "medio": ("Medio", 253, 0.62), "oscuro": ("Oscuro", 252, 0.45)}
#: colores para el sistema cuyo color ya lo lleva otro
RESERVA: List[RGB] = [(0.55, 0.27, 0.07), (0.85, 0.10, 0.55), (0.00, 0.45, 0.45), (0.45, 0.50, 0.00), (0.10, 0.10, 0.45), (0.95, 0.45, 0.45),
                      (0.35, 0.00, 0.35), (0.00, 0.75, 0.45), (0.75, 0.60, 0.00), (0.40, 0.40, 1.00)]
PARECIDO = 0.25                     # dos colores a menos de esta distancia (RGB 0-1) se confunden en el plano
FONDO, GRUESO, GRUESO_ARQ = "FONDO", 0.35, 0.13
CAPA_LEYENDA, CAPA_MUESTRA, CAPA_TEXTOS_ARQ = "CJ_LEYENDA", "CJ_ARQ", "ARQ_TEXTOS"


@dataclass
class Rotulo:
    """Texto de un sistema, centrado en (x, y) de modelo; ``angulo`` en grados."""
    texto: str
    x: float
    y: float
    angulo: float = 0.0


@dataclass
class Sistema:
    """Lo que dibuja un sistema en una planta (mm de modelo). ``clave`` no cambia nunca: con ella se recuerda su color."""
    clave: str
    nombre: str
    banco: str
    color: RGB
    capa: str                                                       # capa del DXF; los rótulos, en la misma con _TXT
    lineas: List[List[Pt]] = field(default_factory=list)            # polilíneas abiertas (para cerrarla, repetir el primer punto)
    rellenos: List[List[Pt]] = field(default_factory=list)          # contornos convexos rellenos
    rotulos: List[Rotulo] = field(default_factory=list)
    flechas: List[Tuple[Pt, Pt]] = field(default_factory=list)      # sentido del fluido: (centro, dirección)

    @property
    def vacio(self) -> bool:
        return not (self.lineas or self.rellenos or self.rotulos)

    def puntos(self) -> List[Pt]:
        return [p for pl in self.lineas + self.rellenos for p in pl] + [(r.x, r.y) for r in self.rotulos]


@dataclass
class TextoArq:
    """Texto del plano de arquitectura, centrado, en mm de modelo."""
    texto: str
    x: float
    y: float
    alto: float
    angulo: float = 0.0


@dataclass
class Arquitectura:
    """Plano de base ya colocado en el modelo (venga de DXF, DWG, PDF o IFC): polilíneas por capa y textos."""
    capas: Dict[str, List[List[Pt]]] = field(default_factory=dict)
    textos: List[TextoArq] = field(default_factory=list)
    avisos: List[str] = field(default_factory=list)

    def puntos(self) -> List[Pt]:
        return [p for pls in self.capas.values() for pl in pls for p in pl]


# ------------------------------------------------------------------ colores
def aci_rgb(i: int) -> RGB:
    """Color aproximado de un índice de AutoCAD de la rueda (10 a 249): matiz cada 15°, cinco brillos y dos saturaciones."""
    h, v = (i - 10) // 10 * 15 / 60.0, (1.0, 0.65, 0.5, 0.3, 0.15)[i % 10 // 2]
    x = 1 - abs(h % 2 - 1)
    c = [(1, x, 0), (x, 1, 0), (0, 1, x), (0, x, 1), (x, 0, 1), (1, 0, x)][int(h) % 6]
    return tuple(v * (k if i % 2 == 0 else 0.5 + k / 2) for k in c)


def aci(color: RGB) -> int:
    """Índice de AutoCAD más parecido a un color; los grises, con los suyos (250 a 255)."""
    if max(color) - min(color) < 0.06:
        return min(((250, 0.2), (251, 0.33), (252, 0.45), (253, 0.62), (254, 0.76)), key=lambda x: abs(x[1] - color[0]))[0]
    return min(range(10, 250), key=lambda i: math.dist(aci_rgb(i), color))


def reparte_colores(sistemas: Sequence[Sistema], elegidos: Optional[Dict[str, RGB]] = None) -> None:
    """Un color distinto para cada sistema. Manda el elegido por el técnico; luego el propio; si se parece a uno ya puesto, el de la
    reserva que más se aleje de todos."""
    elegidos = elegidos or {}
    puestos = [tuple(elegidos[s.clave]) for s in sistemas if s.clave in elegidos]
    for s in sistemas:
        if s.clave in elegidos:
            s.color = tuple(elegidos[s.clave])
            continue
        if any(math.dist(s.color, c) < PARECIDO for c in puestos):
            s.color = max(RESERVA, key=lambda c: min(math.dist(c, q) for q in puestos))
        puestos.append(s.color)


# ------------------------------------------------------------------ geometría y rótulos
def _caja(pts: Sequence[Pt]):
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def _esquinas(x: float, y: float, w: float, h: float, ang: float) -> List[Pt]:
    c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    return [(x + a * c - b * s, y + a * s + b * c) for a, b in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]


def _se_pisan(a: Sequence[Pt], b: Sequence[Pt]) -> bool:
    """¿Se cortan dos rectángulos, aunque estén girados? (ejes separadores)"""
    for q in (a, b):
        for i in (0, 1):
            n = (q[i + 1][1] - q[i][1], q[i][0] - q[i + 1][0])
            pa, pb = ([p[0] * n[0] + p[1] * n[1] for p in r] for r in (a, b))
            if max(pa) <= min(pb) or max(pb) <= min(pa):
                return False
    return True


def coloca_rotulos(sistemas: Sequence[Sistema], alto: float) -> Tuple[List[Tuple[Sistema, Rotulo, List[Pt]]], int]:
    """Rótulos que caben sin pisarse, apartados si hace falta, con su caja; y cuántos no caben. ``alto``: de letra, en mm de modelo."""
    out, fuera = [], 0
    for s in sistemas:
        for r in s.rotulos:
            w, h = len(r.texto) * 0.6 * alto + 0.5 * alto, 1.4 * alto
            c, n = math.cos(math.radians(r.angulo)), math.sin(math.radians(r.angulo))
            for d, e in ((0, 0), (0, 1), (0, -1), (0.6, 0), (-0.6, 0), (0, 2), (0, -2), (0.6, 1), (-0.6, 1), (0.6, -1), (-0.6, -1), (0, 3), (0, -3)):
                x, y = r.x + d * w * c - e * 1.5 * alto * n, r.y + d * w * n + e * 1.5 * alto * c
                caja = _esquinas(x, y, w, h, r.angulo)
                if not any(_se_pisan(caja, q) for _, _, q in out):
                    out.append((s, Rotulo(r.texto, x, y, r.angulo), caja))
                    break
            else:
                fuera += 1
    return out, fuera


def _flecha(c: Pt, u: Pt, largo: float) -> Tuple[List[Pt], List[Pt]]:
    """Asta y punta de una flecha centrada en ``c``."""
    n = math.hypot(*u) or 1.0
    ux, uy = u[0] / n, u[1] / n
    a, b = (c[0] - ux * largo / 2, c[1] - uy * largo / 2), (c[0] + ux * largo / 2, c[1] + uy * largo / 2)
    m, k = (b[0] - ux * largo * 0.4, b[1] - uy * largo * 0.4), largo * 0.16
    return [a, m], [b, (m[0] - uy * k, m[1] + ux * k), (m[0] + uy * k, m[1] - ux * k)]


# ------------------------------------------------------------------ leyenda
def _leyenda(x0: float, y0: float, h: float, sistemas: Sequence[Sistema], hay_arq: bool, notas: Sequence[str]) -> List[P]:
    """Muestra de color y nombre de cada sistema, por banco, hacia abajo desde (x0, y0). En mm de papel."""
    out, y = [P("text", CAPA_LEYENDA, [(x0, y0 - h * 0.7)], "LEYENDA", h * 1.3, 0.0, "l")], y0 - h * 3.0
    banco = None
    for s in sistemas:
        if s.banco != banco:
            banco = s.banco
            out.append(P("text", CAPA_LEYENDA, [(x0, y)], banco, h, 0.0, "l"))
            y -= h * 2.0
        q = [(x0 + 2, y - h * 0.4), (x0 + 14, y - h * 0.4), (x0 + 14, y + h * 0.4), (x0 + 2, y + h * 0.4)]
        out += [P("poly", s.capa, q, fill=True), P("text", CAPA_LEYENDA, [(x0 + 17, y)], s.nombre, h, 0.0, "l")]
        y -= h * 2.0
    if hay_arq:
        out += [P("line", CAPA_MUESTRA, [(x0 + 2, y), (x0 + 14, y)]), P("text", CAPA_LEYENDA, [(x0 + 17, y)], "Arquitectura (plano de base)", h, 0.0, "l")]
        y -= h * 2.0
    y -= h * 0.6
    for n in notas:
        for ln in sheet._wrap(n, int((sheet.TITLE_W - 4) / (0.6 * h * 0.8))):
            out.append(P("text", CAPA_LEYENDA, [(x0, y)], ln, h * 0.8, 0.0, "l"))
            y -= h * 1.5
    return out


NOTAS = ("Los datos completos de cada sistema están en sus propios planos.",)


def _alto_leyenda(prims: Sequence[P]) -> float:
    ys = [p[1] for q in prims for p in q.pts]
    return max(ys) - min(ys) + 4


# ------------------------------------------------------------------ lámina
def lamina(arq: Arquitectura, sistemas: Sequence[Sistema], info: Optional[Dict[str, str]] = None, tono: str = "medio", papel: str = "auto",
           escala: int = 0, toda: bool = False, cfg: Optional[dict] = None, textos: bool = True) -> sheet.Sheet:
    """Lámina de la planta. ``escala`` 0: la que quepa. ``toda``: encuadra el plano entero; si no, las instalaciones y 2 m alrededor.
    Los avisos (lo que no cabe) van en ``Sheet.notes``."""
    c = sheet._cfg(cfg)
    th = float(c["texto_mm"])
    sistemas = [s for s in sistemas if not s.vacio]
    ley = _leyenda(0, 0, th, sistemas, bool(arq.capas), NOTAS)
    lwh = (sheet.TITLE_W, _alto_leyenda(ley))
    pts = [p for s in sistemas for p in s.puntos()]
    if toda or not pts:
        pts = pts + arq.puntos()
    gb, env = _caja(pts or [(0.0, 0.0), (1000.0, 1000.0)]), float(c["entorno_mm"])
    gb = (gb[0] - env, gb[1] - env, gb[2] + env, gb[3] + env)
    formato, esc = sheet.choose(gb, lwh, papel, int(escala or 0), c)
    W, H = sheet.PAPERS[formato]
    vx, vy, vw, vh = sheet.viewport(formato, lwh)
    cx, cy = (gb[0] + gb[2]) / 2, (gb[1] + gb[3]) / 2
    avisos = []
    if (gb[2] - gb[0]) / esc > vw + 0.1 or (gb[3] - gb[1]) / esc > vh + 0.1:
        avisos.append(f"A 1:{esc} en {formato} no cabe todo: lo que se sale del marco no se ve en el PDF. Elige otra escala o «Automática».")
    if lwh[1] > H - 2 * sheet.MARGIN - sheet.TITLE_H - 2 * sheet.GAP:
        avisos.append(f"La leyenda no cabe en {formato}: pisa el cajetín.")

    def T(p: Pt) -> Pt:
        return (vx + vw / 2 + (p[0] - cx) / esc, vy + vh / 2 + (p[1] - cy) / esc)
    hueco = (vx, vy, vx + vw, vy + vh)
    prims: List[P] = list(sheet.frame_prims(W, H))
    gris = (TONOS[tono][2],) * 3
    for pls in arq.capas.values():
        for pl in pls:
            prims += _recorta("RA_ARQ", [T(p) for p in pl], hueco)
    if textos:
        for t in arq.textos:
            q, h = T((t.x, t.y)), t.alto / esc
            if h >= 0.5 and _dentro([q], hueco):                     # menos de medio milímetro no se lee: mancha
                prims.append(P("text", CAPA_TEXTOS_ARQ, [q], t.texto, h, t.angulo))
    estilos = {**dict.fromkeys(("RA_ARQ", CAPA_MUESTRA, CAPA_TEXTOS_ARQ), (GRUESO_ARQ, gris, None)), FONDO: (0.05, (1.0, 1.0, 1.0), None),
               CAPA_LEYENDA: (0.18, (0.0, 0.0, 0.0), None)}
    for s in sistemas:
        estilos[s.capa] = estilos[s.capa + "_TXT"] = (GRUESO, s.color, None)
        for pl in s.rellenos:
            q = [T(p) for p in pl]
            if _dentro(q, hueco):
                prims.append(P("poly", s.capa, q, fill=True))
        for pl in s.lineas:
            prims += _recorta(s.capa, [T(p) for p in pl], hueco)
        for f, u in s.flechas:
            asta, punta = _flecha(T(f), u, th * 1.6)
            if _dentro(asta + punta, hueco):
                prims += [P("line", s.capa, asta), P("poly", s.capa, punta, fill=True)]
    puestos, fuera = coloca_rotulos(sistemas, th * esc)
    for s, r, caja in puestos:
        q = [T(p) for p in caja]
        if _dentro(q, hueco):
            prims += [P("poly", FONDO, q, fill=True), P("text", s.capa + "_TXT", [T((r.x, r.y))], r.texto, th, r.angulo)]
    if fuera:
        avisos.append(f"{fuera} rótulo(s) no caben a 1:{esc} sin pisar a otros y no se han puesto.")
    x0, y0 = W - sheet.MARGIN - sheet.GAP - sheet.TITLE_W, H - sheet.MARGIN - sheet.GAP
    prims += [P(p.kind, p.layer, [(x0 + a, y0 + b) for a, b in p.pts], p.text, p.h, p.angle, p.align, p.fill) for p in ley]
    datos = {"escala": f"1:{esc}", "fecha": _dt.date.today().strftime("%d/%m/%Y"), "programa": "RedIFC", **(info or {})}
    return sheet.Sheet(formato, W, H, esc, prims + sheet.title_prims(W, datos), datos, avisos, estilos)


def _dentro(q: Sequence[Pt], b) -> bool:
    return all(b[0] <= x <= b[2] and b[1] <= y <= b[3] for x, y in q)


def _recorta(capa: str, q: List[Pt], hueco) -> List[P]:
    """Polilínea recortada al hueco del dibujo (entera, si cabe entera)."""
    from .detail_dxf import clip
    a = _caja(q)
    if a[2] < hueco[0] or a[0] > hueco[2] or a[3] < hueco[1] or a[1] > hueco[3]:
        return []
    if _dentro(q, hueco):
        return [P("line", capa, q)]
    return [P("line", capa, list(r)) for r in (clip(u, v, hueco) for u, v in zip(q, q[1:])) if r is not None]


# ------------------------------------------------------------------ DXF
def nombre_capa(nombre: str, usados: Dict[str, str]) -> str:
    """Capa ``ARQ_…`` válida en DXF R12 (31 caracteres, sin tildes ni signos) y sin repetir. ``usados``: nombre del plano → capa."""
    if nombre not in usados:
        s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().upper()
        base = ("ARQ_" + (re.sub(r"[^A-Z0-9_-]+", "_", s).strip("_") or "0"))[:31]
        s, k = base, 2
        while s in usados.values() or s == CAPA_TEXTOS_ARQ:
            s, k = f"{base[:28]}_{k}", k + 1
        usados[nombre] = s
    return usados[nombre]


def _poli(capa: str, q: Sequence[Pt]) -> List[str]:
    if len(q) == 2:
        return dxf_out._line(capa, q[0], q[1])
    cerrada = len(q) > 3 and math.dist(q[0], q[-1]) < 1e-3
    out = dxf_out._ent("POLYLINE", capa, [(66, 1), (10, 0.0), (20, 0.0), (30, 0.0), (70, int(cerrada))])
    for x, y in (q[:-1] if cerrada else q):
        out += ["0", "VERTEX", "8", capa, "10", f"{x:.3f}", "20", f"{y:.3f}", "30", "0.0"]
    return out + ["0", "SEQEND", "8", capa]


def _relleno(capa: str, q: Sequence[Pt]) -> List[str]:
    """Contorno convexo relleno, en triángulos (SOLID)."""
    return [x for i in range(1, len(q) - 1) for x in dxf_out._solid(capa, (q[0], q[i], q[i + 1]))]


def _texto(capa: str, p: Pt, h: float, txt: str, ang: float, izquierda: bool = False) -> List[str]:
    return dxf_out._ent("TEXT", capa, [(10, float(p[0])), (20, float(p[1])), (30, 0.0), (40, float(h)), (1, dxf_out._ascii(txt.replace("…", "..."))),
                                       (50, float(ang)), (72, 0 if izquierda else 1), (11, float(p[0])), (21, float(p[1])), (31, 0.0), (73, 2)])


def escribe_dxf(ruta: str, arq: Arquitectura, sistemas: Sequence[Sistema], al_plano: Callable[[Pt], Pt] = lambda p: p, factor: float = 1.0,
                giro: float = 0.0, escala: int = 100, tono: str = "medio", textos: bool = True, alto_papel: float = 2.5) -> str:
    """DXF R12 en mm. ``al_plano``: del modelo a las coordenadas del plano de arquitectura; ``factor`` y ``giro``, los de la colocación
    de la planta (como en ``dxf_out.write``). ``escala``: la de la lámina, para que los rótulos midan lo mismo al imprimir."""
    M, k = al_plano, 1.0 / (factor or 1.0)
    sistemas = [s for s in sistemas if not s.vacio]
    usados: Dict[str, str] = {}
    capas: Dict[str, int] = {}
    ents: List[str] = []
    gris = TONOS[tono][1]
    for nombre, pls in arq.capas.items():                            # primero la arquitectura: queda debajo
        n = nombre_capa(nombre, usados)
        capas[n] = gris
        for pl in pls:
            ents += _poli(n, [M(p) for p in pl])
    if arq.capas or arq.textos:
        capas[CAPA_TEXTOS_ARQ] = capas[CAPA_MUESTRA] = gris
    for t in arq.textos if textos else ():
        ents += _texto(CAPA_TEXTOS_ARQ, M((t.x, t.y)), t.alto * k, t.texto, t.angulo - giro)
    th = alto_papel * escala
    for s in sistemas:
        capas[s.capa] = capas[s.capa + "_TXT"] = aci(s.color)
        for pl in s.rellenos:
            ents += _relleno(s.capa, [M(p) for p in pl])
        for pl in s.lineas:
            ents += _poli(s.capa, [M(p) for p in pl])
        for f, u in s.flechas:
            asta, punta = _flecha(f, u, th * 1.6)
            ents += _poli(s.capa, [M(p) for p in asta]) + _relleno(s.capa, [M(p) for p in punta])
    for s, r, _ in coloca_rotulos(sistemas, th)[0]:
        ents += _texto(s.capa + "_TXT", M((r.x, r.y)), th * k, r.texto, r.angulo - giro)
    capas[CAPA_LEYENDA] = 7
    todo = [M(p) for p in [p for s in sistemas for p in s.puntos()] + arq.puntos()] or [(0.0, 0.0)]
    b = _caja(todo)
    x0, y0, e = b[2] + 2000.0 * k, b[3], escala * k                   # a la derecha de todo el plano, derecha aunque el plano esté girado
    for p in _leyenda(0, 0, alto_papel, sistemas, bool(arq.capas), NOTAS):
        q = [(x0 + a * e, y0 + c * e) for a, c in p.pts]
        ents += _texto(p.layer, q[0], p.h * e, p.text, 0.0, True) if p.kind == "text" else _relleno(p.layer, q) if p.fill else _poli(p.layer, q)
    cab = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$DWGCODEPAGE", "3", "ANSI_1252", "9", "$INSUNITS", "70", "4",
           "0", "ENDSEC", "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LTYPE", "70", "1", "0", "LTYPE", "2", "CONTINUOUS", "70", "0",
           "3", "Continua", "72", "65", "73", "0", "40", "0.0", "0", "ENDTAB", "0", "TABLE", "2", "LAYER", "70", str(len(capas))]
    for n, color in capas.items():
        cab += ["0", "LAYER", "2", n, "70", "0", "62", str(color), "6", "CONTINUOUS"]
    cab += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    with open(ruta, "w", encoding="cp1252", errors="replace", newline="\r\n") as fh:
        fh.write("\n".join(cab + ents + ["0", "ENDSEC", "0", "EOF"]) + "\n")
    return ruta
