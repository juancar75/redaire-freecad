# SPDX-License-Identifier: GPL-3.0-or-later
"""PDF vectorial de una lámina (``sheet.Sheet``), en Python puro y sin dependencias.

Una página del tamaño del formato, a escala 1:1 de papel (se imprime «tamaño real»). Líneas y
polígonos con el grueso y el color de su capa; textos en Helvetica (fuente base de PDF, codificación
WinAnsi: tildes, ñ, ³, ·, Ø y ° salen bien). El ancho de los textos para centrarlos o alinearlos a
la derecha es aproximado (0,55 de la altura por carácter).
"""
from __future__ import annotations

import math
import zlib
from typing import Dict, List, Tuple

MM = 72.0 / 25.4
CHAR_W = 0.55
#: capa -> (grueso en mm, color RGB 0-1, trazo discontinuo en mm o None)
STYLE: Dict[str, Tuple[float, Tuple[float, float, float], object]] = {
    "RA_MARCO": (0.50, (0, 0, 0), None),
    "RA_CAJETIN": (0.35, (0, 0, 0), None),
    "RA_ARQ": (0.13, (0.62, 0.62, 0.62), None),
    "RA_EJES": (0.13, (0.45, 0.45, 0.45), (4.0, 1.0, 0.5, 1.0)),
    "RA_CONDUCTOS": (0.35, (0.05, 0.25, 0.65), None),
    "RA_TERMINALES": (0.25, (0.0, 0.5, 0.15), None),
    "RA_EQUIPOS": (0.35, (0.35, 0.10, 0.45), None),
    "RA_AISLAMIENTO": (0.13, (0.30, 0.45, 0.75), (1.5, 1.0)),
    "RA_REGISTROS": (0.25, (0.55, 0.25, 0.70), None),
    "RA_MANTENIMIENTO": (0.25, (0.85, 0.45, 0.0), (2.0, 1.0)),
    "RA_MANT_RAYADO": (0.10, (0.95, 0.65, 0.30), None),
    "RA_PUERTOS_AGUA": (0.25, (0.0, 0.35, 0.85), None),
    "RA_PUERTOS_COND": (0.25, (0.0, 0.60, 0.65), None),
    "RA_PUERTOS_FRIG": (0.25, (0.20, 0.55, 0.10), None),
    "RA_PUERTOS_ELEC": (0.25, (0.85, 0.05, 0.05), None),
    "RA_ETIQUETAS": (0.18, (0, 0, 0), None),
    "RA_FLECHAS": (0.25, (0.05, 0.25, 0.65), None),
    "RA_LEYENDA": (0.18, (0, 0, 0), None),
    "RA_TEXTOS": (0.18, (0, 0, 0), None),
    "RA_COTAS": (0.13, (0.10, 0.10, 0.10), None),
    "RG_IDA": (0.35, (0.80, 0.12, 0.10), None),             # suelo radiante (redagua/core/suelo_plano.py)
    "RG_RETORNO": (0.35, (0.10, 0.35, 0.80), None),
    "RG_COLECTOR": (0.35, (0.10, 0.10, 0.10), None),
    "RG_MUEBLES": (0.13, (0.90, 0.90, 0.88), None),
    "RG_FONDO": (0.10, (1.0, 1.0, 1.0), None),
    "RG_ROTULOS": (0.18, (0, 0, 0), None),
    "RG_TERMOSTATO": (0.30, (0.05, 0.45, 0.20), None),
    "RG_CABLE": (0.18, (0.05, 0.45, 0.20), None),
    "RG_CAJA": (0.30, (0.05, 0.45, 0.20), None),
    "RG_PANEL": (0.13, (0.55, 0.45, 0.20), None),
    "RG_PANEL_FONDO": (0.10, (0.99, 0.96, 0.86), None),
    "RG_BANDA": (0.13, (0.95, 0.50, 0.05), None),
    "RG_JUNTA": (0.18, (0.55, 0.15, 0.65), None),
    "RG_FUNDA": (0.13, (0.25, 0.70, 0.88), None),
    "RG_ARMARIO": (0.35, (0.45, 0.45, 0.45), None),
    "RG_FORJADO": (0.13, (0.80, 0.80, 0.80), None),
    "RG_MORTERO": (0.13, (0.91, 0.90, 0.87), None),
    "RG_ACABADO": (0.13, (0.78, 0.62, 0.42), None),
    "RG_TUBO_FONDO": (0.13, (0.72, 0.72, 0.72), None),
    "RG_RED_IDA": (0.35, (0.80, 0.12, 0.10), None),         # bomba de calor y red general (redagua/core/generador_plano.py)
    "RG_RED_RETORNO": (0.35, (0.10, 0.35, 0.80), None),
    "RG_ACS": (0.35, (0.92, 0.50, 0.08), None),
    "RG_AGUA_FRIA": (0.35, (0.25, 0.62, 0.90), None),
    "RG_EQUIPOS": (0.35, (0.10, 0.10, 0.10), None),
    "RG_VALVULAS": (0.18, (0.05, 0.30, 0.15), None),
    "RG_LIBRE": (0.25, (0.55, 0.55, 0.55), None),
    "RF_IDA": (0.35, (0.20, 0.62, 0.90), None),             # fancoils (redagua/core/fancoil_plano.py)
    "RF_RETORNO": (0.35, (0.10, 0.30, 0.70), None),
    "RF_MANDO": (0.18, (0.05, 0.45, 0.20), None),
    "RF_DESAGUE": (0.35, (0.35, 0.55, 0.25), None),
    "RF_FANCOIL": (0.35, (0.45, 0.10, 0.50), None),
    "RF_VALVULAS": (0.18, (0.70, 0.35, 0.05), None),
    "RG_MEMORIA_TITULO": (0.18, (0.10, 0.28, 0.45), None),  # memoria de cálculo (redagua/core/memoria.py)
    "RG_MEMORIA_CABEZA": (0.13, (0.90, 0.94, 0.97), None),
    "RG_MEMORIA_RAYA": (0.10, (0.72, 0.76, 0.80), None),
    "RG_MEMORIA_BIEN": (0.18, (0.08, 0.45, 0.20), None),
    "RG_MEMORIA_MAL": (0.18, (0.75, 0.10, 0.08), None),
    "RG_MEMORIA_OJO": (0.18, (0.72, 0.38, 0.0), None),
}


def _esc(s: str) -> bytes:
    s = s.replace("³", "3").replace("²", "2")            # m3/h: sin superíndices (no todas las fuentes)
    b = s.encode("cp1252", errors="replace")
    return b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _style(layer: str):
    return STYLE.get(layer, (0.18, (0, 0, 0), None))


def content(sheet) -> bytes:
    """Flujo de contenido de la página (coordenadas en mm, con la matriz de cambio a puntos)."""
    out: List[bytes] = [f"{MM:.6f} 0 0 {MM:.6f} 0 0 cm 1 J 1 j".encode()]
    cur = None
    propios = getattr(sheet, "estilos", None) or {}
    for p in sheet.prims:
        lw, (r, g, b), dash = propios.get(p.layer) or _style(p.layer)
        if p.kind in ("line", "poly"):
            key = (lw, r, g, b, dash)
            if key != cur:
                d = "[" + " ".join(f"{x:g}" for x in dash) + "] 0 d" if dash else "[] 0 d"
                out.append(f"{lw:.3f} w {r:.3f} {g:.3f} {b:.3f} RG {r:.3f} {g:.3f} {b:.3f} rg {d}".encode())
                cur = key
            pts = p.pts
            path = f"{pts[0][0]:.3f} {pts[0][1]:.3f} m " + " ".join(f"{x:.3f} {y:.3f} l" for x, y in pts[1:])
            if p.kind == "poly":
                path += " h " + ("B" if p.fill else "S")
            else:
                path += " S"
            out.append(path.encode())
        elif p.kind == "text" and p.text:
            x, y = p.pts[0]
            h = p.h
            w = len(p.text) * CHAR_W * h
            dx = {"l": 0.0, "c": -w / 2, "r": -w}[p.align]
            dy = -0.35 * h                                    # centrado en vertical (como el DXF)
            a = math.radians(p.angle)
            ca, sa = math.cos(a), math.sin(a)
            tx, ty = x + dx * ca - dy * sa, y + dx * sa + dy * ca
            out.append(f"{r:.3f} {g:.3f} {b:.3f} rg BT /F1 {h:.3f} Tf {ca:.5f} {sa:.5f} {-sa:.5f} {ca:.5f} "
                       f"{tx:.3f} {ty:.3f} Tm (".encode() + _esc(p.text) + b") Tj ET")
            cur = None
    return b"\n".join(out)


def write(sheet, path: str, title: str = "") -> str:
    """Escribe el PDF en ``path``: una lámina, o una lista de ellas, cada una en su página."""
    hojas = list(sheet) if isinstance(sheet, (list, tuple)) else [sheet]
    n = len(hojas)
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            f"<< /Type /Pages /Kids [{' '.join(f'{5 + 2 * i} 0 R' for i in range(n))}] /Count {n} >>".encode(),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Producer (RedAire) /Title (" + _esc(title or hojas[0].info.get("plano", "")) + b") >>"]
    for i, h in enumerate(hojas):
        stream = zlib.compress(content(h))
        objs += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {h.width * MM:.2f} {h.height * MM:.2f}] /Resources << /Font << /F1 3 0 R >> >> "
                 f"/Contents {6 + 2 * i} 0 R >>".encode(),
                 f"<< /Length {len(stream)} /Filter /FlateDecode >>\nstream\n".encode() + stream + b"\nendstream"]
    data = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(data))
        data += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(data)
    data += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for o in offs:
        data += f"{o:010d} 00000 n \n".encode()
    data += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R /Info 4 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    with open(path, "wb") as fh:
        fh.write(bytes(data))
    return path
