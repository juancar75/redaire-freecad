# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo de RedAgua para el plano conjunto de todos los bancos (``redaire/gui/conjunto.py``): suelo radiante, bomba de calor, fancoils y BIE.

Sale del mismo inventario que sus láminas, el DXF y el IFC, con los mismos códigos. Aquí van los tubos, las máquinas y los mandos; el panel,
la banda, las juntas y las tablas están en los planos de RedAgua.
"""
from __future__ import annotations

import math

from redaire.core.conjunto import Rotulo, Sistema

from ..core import generador as gn
from ..core import suelo_inventario as iv
from ..core import suelo_plano as sp
from . import pci
from .suelo import de_tipo
from .suelo_piezas import con_generador, inventarios

#: clave → nombre en la leyenda, color y capa del DXF
SISTEMAS = {"suelo_ida": ("Suelo radiante, ida", (0.85, 0.10, 0.10), "RG_SUELO_IDA"), "suelo_retorno": ("Suelo radiante, retorno", (0.10, 0.15, 0.50), "RG_SUELO_RETORNO"),
            "colector": ("Colectores", (0.35, 0.20, 0.10), "RG_COLECTORES"), "mando": ("Termostatos, mandos y cables", (0.0, 0.50, 0.50), "RG_MANDO"),
            "red_ida": ("Red general, ida", (1.0, 0.35, 0.35), "RG_RED_IDA"), "red_retorno": ("Red general, retorno", (0.35, 0.35, 0.95), "RG_RED_RETORNO"),
            "acs": ("Agua caliente sanitaria", (0.90, 0.50, 0.0), "RG_ACS"), "fria": ("Agua fría", (0.25, 0.65, 0.95), "RG_AGUA_FRIA"),
            "fan_ida": ("Fancoils, ida", (0.0, 0.75, 0.80), "RF_IDA"), "fan_retorno": ("Fancoils, retorno", (0.45, 0.25, 0.85), "RF_RETORNO"),
            "desague": ("Desagües de condensados", (0.35, 0.55, 0.15), "RF_DESAGUE"), "maquinas": ("Bomba de calor y fancoils", (0.55, 0.05, 0.45), "RG_MAQUINAS")}
PCI = {"pci_tubo": ("Tubería de las BIE", (0.95, 0.15, 0.45), "RP_TUBERIA"), "pci_bie": ("BIE", (0.60, 0.0, 0.20), "RP_BIE"),
       "pci_grupo": ("Grupo contra incendios", (0.40, 0.0, 0.05), "RP_GRUPO")}
RED = {"rojo": "red_ida", "azul": "red_retorno", "naranja": "acs", "azul_claro": "fria", "verde": "mando"}
FAN = {"azul_claro": "fan_ida", "azul": "fan_retorno", "verde": "mando"}


def sistemas(doc, planta_de) -> dict:
    """{planta: [Sistema]} de lo dibujado en RedAgua."""
    plantas: dict = {}

    def de(z, clave) -> Sistema:
        nombre, color, capa = {**SISTEMAS, **PCI}[clave]
        return plantas.setdefault(planta_de(z), {}).setdefault(clave, Sistema(f"RedAgua:{clave}", nombre, "RedAgua", color, capa))

    def rotulo(s, txt, p, ang=0.0):
        s.rotulos.append(Rotulo(txt, float(p[0]), float(p[1]), ang))

    vs = inventarios(doc)
    for v in vs:
        z = v.zonas[0].z
        for c in v.de(iv.TUBO):
            for i, tramos in enumerate(c.geo["partes"]):
                q = _une([sp._partido(t) for t in tramos])
                if len(q) > 1:
                    de(z, "suelo_ida" if i < 2 else "suelo_retorno").lineas.append(q)
            rotulo(de(z, "suelo_ida"), c.codigo, c.geo["centro"])
        col = [tuple(p[:2]) for p in v.planta_colector]
        de(z, "colector").rellenos.append(col)
        rotulo(de(z, "colector"), v.codigo, _centro(col))
        for w in v.de(iv.CABLE):
            de(z, "mando").lineas.append([tuple(p[:2]) for p in w.geo["ruta"]])
        for t in v.de(iv.TERMOSTATO):
            x, y = t.geo["pos"][:2]
            de(z, "mando").lineas.append(_circulo((x, y), 80.0))
            rotulo(de(z, "mando"), t.codigo, (x + t.geo["sentido"][0] * 450, y + t.geo["sentido"][1] * 300))
    for g in con_generador(doc, vs):
        fan = not isinstance(g, gn.Generador)
        o = doc.getObject(g.id)
        o = getattr(o, "Maquina", None) or o if fan else o
        z = o.PosInterior.z
        for p in g.piezas:
            if p.clase in ("tuberia", "cable", "desague"):
                clave = "desague" if p.clase == "desague" else (FAN if fan else RED)[p.geo["color"]]
                q = _une([[tuple(a[:2]) for a in p.geo["eje"]]])
                if len(q) < 2:                                   # montante: un círculo
                    de(z, clave).lineas.append(_circulo(tuple(p.geo["eje"][0][:2]), 30.0))
                    continue
                s = de(z, clave)
                s.lineas.append(q)
                a, b = max(zip(q, q[1:]), key=lambda x: math.dist(*x))
                if p.clase == "tuberia" and math.dist(a, b) > 1500:
                    ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
                    ang = ang - 180 if ang > 90 else ang + 180 if ang <= -90 else ang
                    r = math.radians(ang)
                    lado = -250 if clave.endswith("retorno") else 250
                    rotulo(s, f"{p.codigo} Ø{p.tipo.split('|')[1]}", ((a[0] + b[0]) / 2 - math.sin(r) * lado, (a[1] + b[1]) / 2 + math.cos(r) * lado), ang)
            elif p.clase in ("fancoil", "bomba", "interior") and p.geo.get("planta"):
                q = [tuple(a[:2]) for a in p.geo["planta"]]
                de(z, "maquinas").lineas.append(q + q[:1])
                rotulo(de(z, "maquinas"), p.codigo, _centro(q))
            elif p.clase == "mando" and p.geo.get("planta"):
                q = [tuple(a[:2]) for a in p.geo["planta"]]
                de(z, "mando").lineas.append(q + q[:1])
    _pci(doc, de, rotulo)
    orden = [*SISTEMAS, *PCI]
    return {k: [d[c] for c in orden if c in d] for k, d in plantas.items()}


def _pci(doc, de, rotulo) -> None:
    """Las BIE, su tubería con los diámetros y el grupo."""
    for b in de_tipo(doc, pci.Bie):
        p, n, w, h = b.Posicion, b.Sentido, pci.ARMARIO[0] / 2, pci.ARMARIO[1]
        de(p.z, "pci_bie").rellenos.append([(p.x - n.y * i + n.x * j, p.y + n.x * i + n.y * j) for i, j in ((-w, 0), (w, 0), (w, h), (-w, h))])
        rotulo(de(p.z, "pci_bie"), b.Codigo, (p.x + n.x * 1400, p.y + n.y * 700))            # el rótulo es más ancho que alto
    for g in de_tipo(doc, pci.Grupo):
        p = g.Posicion
        de(p.z, "pci_grupo").lineas.append([(p.x + x, p.y + y) for x, y in ((-500, -500), (500, -500), (500, 500), (-500, 500), (-500, -500))])
        rotulo(de(p.z, "pci_grupo"), "Grupo PCI", (p.x, p.y + 750))
    for o in de_tipo(doc, pci.Tuberia):
        if not pci.trazada(o):
            continue
        for t in pci.red_de(o).tramos:
            for a, b in zip(t.pts, t.pts[1:]):
                s = de(min(a[2], b[2]), "pci_tubo")
                if math.dist(a[:2], b[:2]) < 1.0:                     # montante: un círculo en las plantas de sus dos extremos
                    otra = de(max(a[2], b[2]), "pci_tubo")
                    for x in [s] if otra is s else [s, otra]:
                        x.lineas.append(_circulo(a[:2], 60.0 if x is s is otra else 120.0))
                    continue
                s.lineas.append([tuple(a[:2]), tuple(b[:2])])
                if math.dist(a[:2], b[:2]) > 3000:
                    ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
                    ang = ang - 180 if ang > 90 else ang + 180 if ang <= -90 else ang
                    k = math.radians(ang)
                    rotulo(s, f"DN{t.dn}", ((a[0] + b[0]) / 2 - math.sin(k) * 250, (a[1] + b[1]) / 2 + math.cos(k) * 250), ang)


def _une(trozos) -> list:
    """Trozos seguidos en una sola polilínea, sin puntos repetidos."""
    out: list = []
    for q in trozos:
        for p in q:
            p = (float(p[0]), float(p[1]))
            if not out or math.dist(p, out[-1]) > 0.5:
                out.append(p)
    return out


def _centro(q):
    return (sum(p[0] for p in q) / len(q), sum(p[1] for p in q) / len(q))


def _circulo(c, r, n=16):
    return [(c[0] + r * math.cos(2 * math.pi * i / n), c[1] + r * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
