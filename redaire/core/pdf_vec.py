# SPDX-License-Identifier: GPL-3.0-or-later
"""Lector de PDF vectorial para usar un plano en PDF como plantilla de una planta.

Python puro (zlib de la biblioteca estándar): lee las **líneas** de una página, no el resto del formato.

Qué lee: el árbol de páginas (también con objetos en ObjStm y tablas xref en flujo, PDF 1.5+), los flujos de
contenido con FlateDecode, ASCIIHexDecode o ASCII85Decode, los Form XObject anidados (con su /Matrix), la matriz
``cm``, ``q``/``Q``, los trazos ``m l c v y re h`` y su pintado (``S s f F f* B B* b b*``; ``n`` descarta) y el
giro de la página (/Rotate). Las **capas** del PDF (contenido opcional /OC, las que sacan AutoCAD y GstarCAD al
trazar a PDF) dan el nombre de capa; sin capas, se agrupa por color: «PDF trazo #RRGGBB» y «PDF relleno #RRGGBB»
(los rellenos suelen ser sombreados y se pueden apagar).
Qué no lee: textos, imágenes (un PDF **escaneado** no tiene líneas: se avisa), cifrado y sombreados de degradado.

Escala: el PDF está en puntos de papel (1 pt = 25,4/72 mm). El plano a escala 1:N se lleva a mm de obra con
``scale_n`` = N (mm de papel × N). Es la escala de impresión que pone el cajetín; se comprueba luego con
«Escala por dos puntos» midiendo una cota conocida.

Resultado: :class:`core.dxf.Drawing` (mismo formato que un DXF), con las curvas pasadas a polilíneas.
"""
from __future__ import annotations

import base64
import re
import zlib
from typing import Dict, List, Optional, Tuple

from .dxf import Drawing

PT_MM = 25.4 / 72.0          # 1 punto PDF en mm de papel
BEZIER_STEPS = 8             # segmentos por curva de Bézier (dibujo)
MAX_FORM_DEPTH = 12

Matrix = Tuple[float, float, float, float, float, float]
ID: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


class Ref:
    """Referencia indirecta «n g R»."""
    __slots__ = ("num",)

    def __init__(self, num: int):
        self.num = num

    def __repr__(self):
        return f"Ref({self.num})"


class Name(str):
    """Nombre PDF (/Nombre), sin la barra."""


class Op(str):
    """Operador de un flujo de contenido."""


# ---------------------------------------------------------------- analizador de objetos
_WS = b" \t\r\n\x0c\x00"
_DELIM = b"()<>[]{}/%"
_NUM = re.compile(rb"[+-]?(?:\d+\.?\d*|\.\d+)")


class _Lexer:
    """Lector de objetos PDF sobre unos bytes (sirve para el fichero y para los flujos de contenido)."""

    def __init__(self, data: bytes, pos: int = 0, refs: bool = True):
        self.refs = refs
        self.d = data
        self.p = pos
        self.n = len(data)

    def skip_ws(self):
        d, n = self.d, self.n
        while self.p < n:
            c = d[self.p]
            if c in _WS:
                self.p += 1
            elif c == 0x25:                      # % comentario
                while self.p < n and d[self.p] not in b"\r\n":
                    self.p += 1
            else:
                break

    def token(self):
        """Siguiente objeto o palabra clave; None al final."""
        self.skip_ws()
        if self.p >= self.n:
            return None
        d = self.d
        c = d[self.p]
        if c == 0x2F:                            # /Nombre
            s = self.p + 1
            self.p = s
            while self.p < self.n and d[self.p] not in _WS and d[self.p] not in _DELIM:
                self.p += 1
            raw = d[s:self.p].decode("latin-1")
            return Name(re.sub(r"#([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), raw))
        if c == 0x28:                            # (cadena)
            return self._string()
        if c == 0x3C:
            if self.p + 1 < self.n and d[self.p + 1] == 0x3C:
                self.p += 2
                return self._dict()
            e = d.find(b">", self.p)
            e = self.n if e < 0 else e
            hx = re.sub(rb"\s", b"", d[self.p + 1:e])
            self.p = e + 1
            if len(hx) % 2:
                hx += b"0"
            try:
                return bytes.fromhex(hx.decode("latin-1"))
            except ValueError:
                return b""
        if c == 0x5B:                            # [array]
            self.p += 1
            out = []
            while True:
                t = self.token()
                if t is None or (isinstance(t, Op) and t == "]"):
                    return out
                out.append(t)
        if c in b"]>)}{":
            self.p += 1
            if c == 0x3E and self.p < self.n and d[self.p] == 0x3E:
                self.p += 1
                return Op(">>")
            return Op(chr(c))
        m = _NUM.match(d, self.p)
        if m and m.end() > self.p:
            self.p = m.end()
            s = m.group(0)
            if b"." in s:
                return float(s)
            v = int(s)
            # «n g R» → referencia
            save = self.p
            m2 = re.match(rb"\s+(\d+)\s+R(?![A-Za-z])", d[self.p:self.p + 24]) if self.refs else None
            if m2:
                self.p = save + m2.end()
                return Ref(v)
            return v
        s = self.p
        while self.p < self.n and d[self.p] not in _WS and d[self.p] not in _DELIM:
            self.p += 1
        if self.p == s:
            self.p += 1
        w = d[s:self.p].decode("latin-1")
        if w == "true":
            return True
        if w == "false":
            return False
        if w == "null":
            return None
        return Op(w)

    def _string(self) -> bytes:
        d = self.d
        depth, i, out = 0, self.p, bytearray()
        i += 1
        while i < self.n:
            c = d[i]
            if c == 0x5C:                        # \ escape
                i += 2
                continue
            if c == 0x28:
                depth += 1
            elif c == 0x29:
                if depth == 0:
                    out = d[self.p + 1:i]
                    self.p = i + 1
                    return bytes(out)
                depth -= 1
            i += 1
        self.p = self.n
        return bytes(out)

    def _dict(self) -> dict:
        out = {}
        while True:
            k = self.token()
            if k is None or (isinstance(k, Op) and k == ">>"):
                return out
            v = self.token()
            if isinstance(k, Name):
                out[str(k)] = v


# ---------------------------------------------------------------- fichero
class Stream:
    """Flujo: diccionario y bytes sin decodificar."""

    def __init__(self, dic: dict, raw: bytes):
        self.dic = dic
        self.raw = raw


_OBJ_RE = re.compile(rb"(?<![0-9])(\d+)\s+(\d+)\s+obj\b")


class Pdf:
    """Objetos del PDF (se leen todos los «n g obj» por barrido: aguanta tablas xref rotas)."""

    def __init__(self, data: bytes):
        if not data.startswith(b"%PDF") and b"%PDF" not in data[:1024]:
            raise ValueError("no es un PDF")
        self.data = data
        self.objs: Dict[int, object] = {}
        self._scan()
        if any(isinstance(o, dict) and "Encrypt" in o for o in self._trailers()):
            raise ValueError("PDF cifrado: guárdalo sin contraseña ni protección e inténtalo de nuevo")

    def _trailers(self):
        out = []
        for m in re.finditer(rb"trailer\s*<<", self.data):
            lx = _Lexer(self.data, m.end() - 2)
            out.append(lx.token())
        for o in self.objs.values():
            if isinstance(o, Stream) and o.dic.get("Type") == "XRef":
                out.append(o.dic)
        return out

    def _scan(self):
        d = self.data
        for m in _OBJ_RE.finditer(d):
            num = int(m.group(1))
            lx = _Lexer(d, m.end())
            try:
                obj = lx.token()
            except Exception:
                continue
            lx.skip_ws()
            if isinstance(obj, dict) and d.startswith(b"stream", lx.p):
                s = lx.p + 6
                if d[s:s + 2] == b"\r\n":
                    s += 2
                elif d[s:s + 1] in (b"\n", b"\r"):
                    s += 1
                ln = obj.get("Length")
                e = -1
                if isinstance(ln, int) and 0 <= ln and d.startswith(b"endstream", _skip(d, s + ln)):
                    e = s + ln
                if e < 0:
                    e = d.find(b"endstream", s)
                    e = len(d) if e < 0 else e
                    while e > s and d[e - 1] in b"\r\n":
                        e -= 1
                obj = Stream(obj, d[s:e])
            self.objs[num] = obj               # el último gana (actualizaciones incrementales)
        # objetos comprimidos en ObjStm
        for o in list(self.objs.values()):
            if isinstance(o, Stream) and o.dic.get("Type") == "ObjStm":
                try:
                    raw = self.decode(o)
                except Exception:
                    continue
                n, first = int(o.dic.get("N", 0)), int(o.dic.get("First", 0))
                lx = _Lexer(raw)
                pairs = []
                for _ in range(n):
                    a, b = lx.token(), lx.token()
                    if not isinstance(a, int) or not isinstance(b, int):
                        break
                    pairs.append((a, b))
                for num, off in pairs:
                    if num in self.objs:
                        continue
                    try:
                        self.objs[num] = _Lexer(raw, first + off).token()
                    except Exception:
                        pass

    def get(self, o):
        """Resuelve referencias."""
        seen = 0
        while isinstance(o, Ref) and seen < 32:
            o = self.objs.get(o.num)
            seen += 1
        return o

    def decode(self, s: Stream) -> bytes:
        """Bytes del flujo tras sus filtros."""
        flt = self.get(s.dic.get("Filter"))
        flts = flt if isinstance(flt, list) else ([flt] if flt else [])
        data = s.raw
        for f in flts:
            f = str(self.get(f))
            if f in ("FlateDecode", "Fl"):
                try:
                    data = zlib.decompress(data)
                except zlib.error:
                    data = zlib.decompressobj().decompress(data)
            elif f in ("ASCIIHexDecode", "AHx"):
                hx = re.sub(rb"[^0-9A-Fa-f]", b"", data.split(b">")[0])
                data = bytes.fromhex((hx + b"0" * (len(hx) % 2)).decode())
            elif f in ("ASCII85Decode", "A85"):
                t = re.sub(rb"\s", b"", data)
                if t.startswith(b"<~"):
                    t = t[2:]
                t = t.split(b"~>")[0]
                data = base64.a85decode(t)
            else:
                raise ValueError(f"filtro no soportado: {f}")
        return data

    # ----------------------------------------------------------- páginas
    def pages(self) -> List[dict]:
        """Diccionarios de página, en orden, con Resources/MediaBox/Rotate heredados."""
        root = None
        for t in self._trailers():
            if isinstance(t, dict) and "Root" in t:
                root = self.get(t["Root"])
                if isinstance(root, dict):
                    break
        if not isinstance(root, dict):
            root = next((o for o in self.objs.values() if isinstance(o, dict) and o.get("Type") == "Catalog"), None)
        out: List[dict] = []
        if isinstance(root, dict):
            self._walk(self.get(root.get("Pages")), {}, out, 0)
        if not out:                              # árbol roto: páginas sueltas
            out = [o for o in self.objs.values() if isinstance(o, dict) and o.get("Type") == "Page"]
        return out

    def _walk(self, node, inh, out, depth):
        if not isinstance(node, dict) or depth > 64:
            return
        inh = dict(inh)
        for k in ("Resources", "MediaBox", "CropBox", "Rotate"):
            if k in node:
                inh[k] = node[k]
        if node.get("Type") == "Page" or "Kids" not in node:
            pg = dict(inh)
            pg.update(node)
            out.append(pg)
            return
        for k in self.get(node.get("Kids")) or []:
            self._walk(self.get(k), inh, out, depth + 1)


def _skip(d: bytes, i: int) -> int:
    while i < len(d) and d[i] in _WS:
        i += 1
    return i


# ---------------------------------------------------------------- matrices
def _mul(a: Matrix, b: Matrix) -> Matrix:
    """a · b (primero a, luego b), convenio PDF."""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def _apply(m: Matrix, x: float, y: float) -> Tuple[float, float]:
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def _hexcol(c) -> str:
    try:
        r, g, b = [max(0, min(255, int(round(float(v) * 255)))) for v in c]
    except Exception:
        return "#000000"
    return f"#{r:02X}{g:02X}{b:02X}"


def _color(vals) -> Tuple[float, float, float]:
    """Color de los operandos (gris, RGB o CMYK) en RGB 0..1."""
    v = [float(x) for x in vals if isinstance(x, (int, float))]
    if len(v) == 1:
        return (v[0], v[0], v[0])
    if len(v) == 3:
        return (v[0], v[1], v[2])
    if len(v) == 4:
        c, m, y, k = v
        return ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
    return (0.0, 0.0, 0.0)


# ---------------------------------------------------------------- intérprete
class _State:
    __slots__ = ("ctm", "stroke", "fill")

    def __init__(self, ctm=ID, stroke=(0.0, 0.0, 0.0), fill=(0.0, 0.0, 0.0)):
        self.ctm, self.stroke, self.fill = ctm, stroke, fill

    def copy(self):
        return _State(self.ctm, self.stroke, self.fill)


class _Interp:
    def __init__(self, pdf: Pdf, out: Drawing, base: Matrix):
        self.pdf = pdf
        self.out = out
        self.base = base
        self.images = 0
        self.paths = 0
        self.oc_stack: List[Optional[str]] = []

    def layer(self, kind: str, st: _State) -> str:
        oc = next((n for n in reversed(self.oc_stack) if n), None)
        if oc:
            return oc
        return f"PDF {kind} {_hexcol(st.stroke if kind == 'trazo' else st.fill)}"

    def run(self, data: bytes, res: dict, st: _State, depth: int = 0):
        pdf = self.pdf
        res = pdf.get(res) or {}
        lx = _Lexer(data, refs=False)
        ops: list = []
        stack: List[_State] = []
        subpaths: List[List[Tuple[float, float]]] = []
        cur: List[Tuple[float, float]] = []
        start = (0.0, 0.0)
        last = (0.0, 0.0)
        in_text = False

        def flush_cur():
            nonlocal cur
            if len(cur) >= 2:
                subpaths.append(cur)
            cur = []

        def paint(kind: Optional[str]):
            nonlocal subpaths
            flush_cur()
            if kind is not None:
                m = _mul(st.ctm, self.base)
                lay = self.layer(kind, st)
                for sp in subpaths:
                    self.out.add(lay, [_apply(m, x, y) for x, y in sp])
                self.paths += len(subpaths)
            subpaths = []

        while True:
            t = lx.token()
            if t is None:
                break
            if not isinstance(t, Op):
                ops.append(t)
                continue
            o = str(t)
            a = ops
            ops = []
            try:
                if o == "BT":
                    in_text = True
                elif o == "ET":
                    in_text = False
                elif in_text:
                    continue
                elif o == "BI":                  # imagen en línea: saltar hasta EI
                    i = lx.d.find(b"ID", lx.p)
                    j = lx.d.find(b"EI", i + 3 if i >= 0 else lx.p)
                    while j >= 0 and not (j + 2 >= lx.n or lx.d[j + 2] in _WS):
                        j = lx.d.find(b"EI", j + 2)
                    lx.p = lx.n if j < 0 else j + 2
                    self.images += 1
                elif o == "q":
                    stack.append(st.copy())
                elif o == "Q":
                    if stack:
                        st = stack.pop()
                elif o == "cm" and len(a) >= 6:
                    st.ctm = _mul(tuple(float(v) for v in a[-6:]), st.ctm)
                elif o == "m" and len(a) >= 2:
                    flush_cur()
                    start = last = (float(a[-2]), float(a[-1]))
                    cur = [start]
                elif o == "l" and len(a) >= 2:
                    last = (float(a[-2]), float(a[-1]))
                    if not cur:
                        cur = [last]
                    else:
                        cur.append(last)
                elif o in ("c", "v", "y"):
                    v = [float(x) for x in a]
                    p0 = last
                    if o == "c" and len(v) >= 6:
                        p1, p2, p3 = (v[-6], v[-5]), (v[-4], v[-3]), (v[-2], v[-1])
                    elif o == "v" and len(v) >= 4:
                        p1, p2, p3 = p0, (v[-4], v[-3]), (v[-2], v[-1])
                    elif o == "y" and len(v) >= 4:
                        p1, p2, p3 = (v[-4], v[-3]), (v[-2], v[-1]), (v[-2], v[-1])
                    else:
                        continue
                    if not cur:
                        cur = [p0]
                    for k in range(1, BEZIER_STEPS + 1):
                        s = k / BEZIER_STEPS
                        r = 1 - s
                        cur.append((r ** 3 * p0[0] + 3 * r * r * s * p1[0] + 3 * r * s * s * p2[0] + s ** 3 * p3[0],
                                    r ** 3 * p0[1] + 3 * r * r * s * p1[1] + 3 * r * s * s * p2[1] + s ** 3 * p3[1]))
                    last = p3
                elif o == "h":
                    if cur:
                        cur.append(start)
                        last = start
                elif o == "re" and len(a) >= 4:
                    flush_cur()
                    x, y, w, h = (float(v) for v in a[-4:])
                    subpaths.append([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)])
                    start = last = (x, y)
                elif o in ("S", "s"):
                    if o == "s" and cur:
                        cur.append(start)
                    paint("trazo")
                elif o in ("f", "F", "f*"):
                    if cur:
                        cur.append(start)
                    paint("relleno")
                elif o in ("B", "B*", "b", "b*"):
                    if cur and o.startswith("b"):
                        cur.append(start)
                    paint("trazo")
                elif o == "n":
                    paint(None)
                elif o in ("RG", "K", "G", "SC", "SCN"):
                    st.stroke = _color(a)
                elif o in ("rg", "k", "g", "sc", "scn"):
                    st.fill = _color(a)
                elif o == "BDC":
                    name = None
                    if len(a) >= 2 and isinstance(a[0], Name) and a[0] == "OC":
                        props = pdf.get(res.get("Properties")) or {}
                        p = a[1]
                        ocg = pdf.get(props.get(str(p))) if isinstance(p, Name) else pdf.get(p)
                        if isinstance(ocg, dict):
                            nm = pdf.get(ocg.get("Name"))
                            if isinstance(nm, bytes):
                                name = _text(nm)
                    self.oc_stack.append(name)
                elif o == "BMC":
                    self.oc_stack.append(None)
                elif o == "EMC":
                    if self.oc_stack:
                        self.oc_stack.pop()
                elif o == "Do" and a and isinstance(a[-1], Name):
                    xo = pdf.get((pdf.get(res.get("XObject")) or {}).get(str(a[-1])))
                    if not isinstance(xo, Stream):
                        continue
                    sub = xo.dic.get("Subtype")
                    if sub == "Image":
                        self.images += 1
                    elif sub == "Form" and depth < MAX_FORM_DEPTH:
                        mtx = pdf.get(xo.dic.get("Matrix")) or list(ID)
                        s2 = st.copy()
                        s2.ctm = _mul(tuple(float(v) for v in mtx), st.ctm)
                        oc = pdf.get(xo.dic.get("OC"))
                        nm = pdf.get(oc.get("Name")) if isinstance(oc, dict) else None
                        self.oc_stack.append(_text(nm) if isinstance(nm, bytes) else None)
                        try:
                            self.run(pdf.decode(xo), xo.dic.get("Resources") or res, s2, depth + 1)
                        finally:
                            self.oc_stack.pop()
            except (TypeError, ValueError, IndexError):
                continue                         # operador con operandos raros: se ignora


def _text(b: bytes) -> str:
    """Cadena PDF → texto (UTF-16 con BOM o PDFDocEncoding ≈ latin-1)."""
    if b.startswith(b"\xfe\xff"):
        return b[2:].decode("utf-16-be", errors="replace")
    return b.decode("latin-1", errors="replace")


# ---------------------------------------------------------------- API
def page_count(path: str) -> int:
    """Número de páginas del PDF."""
    with open(path, "rb") as fh:
        return len(Pdf(fh.read()).pages())


def read(path: str, page: int = 1, scale_n: float = 100.0) -> Drawing:
    """Lee la página ``page`` (desde 1) a escala 1:``scale_n``. Coordenadas en mm de obra, origen en la esquina
    inferior izquierda de la página (tras su giro)."""
    with open(path, "rb") as fh:
        return parse(fh.read(), page, scale_n)


def parse(data: bytes, page: int = 1, scale_n: float = 100.0) -> Drawing:
    """Como :func:`read`, desde los bytes."""
    if scale_n <= 0:
        raise ValueError("la escala 1:N debe ser positiva")
    pdf = Pdf(data)
    pages = pdf.pages()
    if not pages:
        raise ValueError("el PDF no tiene páginas")
    if not 1 <= page <= len(pages):
        raise ValueError(f"el PDF tiene {len(pages)} página(s): no hay página {page}")
    pg = pages[page - 1]
    box = [float(v) for v in (pdf.get(pg.get("CropBox")) or pdf.get(pg.get("MediaBox")) or [0, 0, 612, 792])]
    x0, y0, x1, y1 = min(box[0], box[2]), min(box[1], box[3]), max(box[0], box[2]), max(box[1], box[3])
    rot = int(pdf.get(pg.get("Rotate")) or 0) % 360
    k = PT_MM * scale_n
    # llevar la caja a (0,0) y girar como se ve en pantalla (Rotate es en sentido horario)
    m: Matrix = (1.0, 0.0, 0.0, 1.0, -x0, -y0)
    w, h = x1 - x0, y1 - y0
    if rot == 90:
        m = _mul(m, (0.0, -1.0, 1.0, 0.0, 0.0, w))
    elif rot == 180:
        m = _mul(m, (-1.0, 0.0, 0.0, -1.0, w, h))
    elif rot == 270:
        m = _mul(m, (0.0, 1.0, -1.0, 0.0, h, 0.0))
    m = _mul(m, (k, 0.0, 0.0, k, 0.0, 0.0))
    out = Drawing(scale_to_mm=k, units_src=f"PDF 1:{scale_n:g}")
    it = _Interp(pdf, out, m)
    contents = pdf.get(pg.get("Contents"))
    streams = contents if isinstance(contents, list) else [contents]
    data_all = b""
    for s in streams:
        s = pdf.get(s)
        if isinstance(s, Stream):
            try:
                data_all += pdf.decode(s) + b"\n"
            except Exception as e:
                out.warnings.append(f"Un flujo de la página no se pudo leer ({e}).")
    it.run(data_all, pg.get("Resources") or {}, _State())
    if out.count == 0:
        if it.images:
            out.warnings.append("La página es una imagen (PDF escaneado o rasterizado): no tiene líneas que leer. "
                                "Pide el plano en DWG, DXF o PDF vectorial (trazado desde el CAD).")
        else:
            out.warnings.append("La página no tiene líneas.")
    elif it.images:
        out.warnings.append(f"La página tiene además {it.images} imagen(es), que no se cargan.")
    out.warnings.append(f"Escala 1:{scale_n:g} supuesta por ti: compruébala con «Escala por dos puntos» midiendo una "
                        "cota conocida del plano.")
    return out
