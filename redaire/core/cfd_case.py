# SPDX-License-Identifier: GPL-3.0-or-later
"""Caso de OpenFOAM para ver el barrido del aire en una planta de garaje (sin FreeCAD, se prueba sin pantalla).

RedAire monta el caso él solo con lo que ya tiene dibujado:
  - dominio: el volumen de aire de la zona de garaje (contorno en planta × altura libre);
  - obstáculos: vigas (de su cara inferior al techo), pilares y los conductos de la red;
  - rejillas de extracción: salida con su caudal por su **área efectiva** (Ak de la ficha); la aspiración la
    calcula el propio CFD y no tiene «alcance» (``SRC_RETORNO``: Krueger a1-6 y a1-14, Titus B22, Price EG-4);
  - rejillas de impulsión/aportación mecánica: entrada con su caudal por su área efectiva y hacia donde mira la
    rejilla, de modo que el chorro sale a la velocidad efectiva vk de la ficha y su **alcance** sale del cálculo;
  - admisión natural: abertura a presión ambiente (entra lo que pida la extracción).

Cálculo: aire incompresible en régimen permanente (simpleFoam, k-ε), malla cartesiana de ``cell`` mm (blockMesh)
recortada y refinada junto a rejillas y obstáculos (snappyHexMesh). Muestreo de la velocidad a la altura de las
personas (1,7 m) en una malla de puntos, que RedAire lee para dibujar las **zonas de baja velocidad** (aire casi
quieto: barrido pobre) y resumirlas.

Pensado para OpenFOAM de ESI (openfoam.com, v1912 o posterior: el que instala CfdOF en Windows). Criterios de
RedAire (no son norma; VERIFICAR con el proyecto): celda 0,5 m, rejilla como caja de 0,1 m de fondo, umbral de
baja velocidad 0,1 m/s, 1,7 m de altura de muestreo. El CTE no pide CFD con conductos y rejillas: es una ayuda
para ver el barrido y justificarlo si lo pide el técnico municipal.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

Pt = Tuple[float, float]
V3 = Tuple[float, float, float]

CELL_MM = 500.0              # tamaño de celda de fondo (criterio RedAire)
REFINE = 2                   # niveles de refinado junto a rejillas (0,5 → 0,125 m)
GRILLE_DEPTH = 300.0         # mm de fondo de la caja de la rejilla (el conducto de detrás)
MAX_LEVEL = 5                # refinado máximo junto a una rejilla (0,5 m / 32 = 16 mm)
SAMPLE_H = 1700.0            # mm sobre el suelo: altura de muestreo (personas)
SAMPLE_STEP = 1000.0         # mm entre puntos de muestreo
SLOW_V = 0.10                # m/s: por debajo, aire casi quieto (Libro Blanco AEDICI 2026, 7.1, criterio A)
FAST_V = 3.0                 # m/s: máx. en viales con plazas, garaje vacío (Libro Blanco 7.1, criterio D; 5 m/s
                             # en rutas de escape y rampas, criterio B, BS 7346-7 9.1.9)
SRC_LB = "Libro Blanco de la Ventilación en Aparcamientos (AEDICI, 2026), apdo. 7.1 y tabla 7-1"
ITERATIONS = 1500
SRC = "OpenFOAM (simpleFoam, k-ε, régimen permanente); caso montado por RedAire"
#: por qué las rejillas de extracción van como salida con su caudal por su Ak y sin «alcance»: la aspiración solo
#: mueve el aire a su alrededor inmediato (velocidad que cae muy deprisa con la distancia, ~1 longitud de la rejilla)
SRC_RETORNO = ("Rejillas de retorno o extracción: Krueger, «Air Distribution Engineering» (2012), págs. a1-6 (Return "
               "Intake) y a1-14 (Return and Exhaust Openings); Titus, «Engineering Guidelines» (2018), pág. B22 "
               "(Step 4 - Return Intake); Price, «Engineering Guide Air Distribution», pág. EG-4. El aire de la sala "
               "no se ve afectado más allá de una longitud característica de la rejilla; ningún fabricante da alcance "
               "de aspiración. El barrido lo deciden la admisión y su recorrido")


@dataclass
class Prism:
    """Obstáculo: polígono en planta (mm) entre dos cotas (mm)."""
    name: str
    poly: List[Pt]
    z0: float
    z1: float


@dataclass
class Grille:
    """Rejilla en el caso: centro de la cara vista, normal hacia el local, lados de la cara (área efectiva) y caudal."""
    name: str
    kind: str                     # extraccion | impulsion
    center: V3
    normal: V3
    w: float                      # mm (lado horizontal de la cara del área efectiva)
    h: float                      # mm
    q: float                      # m³/h
    vk: Optional[float] = None    # m/s de la ficha (si la hay)
    throw: Optional[float] = None  # m, alcance de la ficha
    note: str = ""


@dataclass
class Opening:
    """Abertura de admisión natural: caja w × h × 0,3 m centrada en ``center`` (todo a presión ambiente)."""
    name: str
    center: V3
    w: float
    h: float


@dataclass
class CfdInput:
    floor: str
    zones: List[List[Pt]]                 # contornos (mm)
    z_floor: float                        # mm
    height: float                         # mm de altura libre (suelo a techo)
    obstacles: List[Prism] = field(default_factory=list)
    grilles: List[Grille] = field(default_factory=list)
    openings: List[Opening] = field(default_factory=list)
    cell: float = CELL_MM
    iterations: int = ITERATIONS


# ------------------------------------------------------------------ geometría
def _norm(v):
    L = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / L for c in v)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _tri(f, a, b, c):
    n = _norm(_cross(tuple(b[i] - a[i] for i in range(3)), tuple(c[i] - a[i] for i in range(3))))
    f.append(f"  facet normal {n[0]:.6g} {n[1]:.6g} {n[2]:.6g}\n    outer loop\n"
             + "".join(f"      vertex {p[0]:.6g} {p[1]:.6g} {p[2]:.6g}\n" for p in (a, b, c))
             + "    endloop\n  endfacet\n")


def _ccw(poly):
    s = sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
            for i in range(len(poly)))
    return poly if s > 0 else list(reversed(poly))


def _ear_triangles(poly):
    """Triangulación por orejas de un polígono simple antihorario (índices)."""
    idx = list(range(len(poly)))
    out = []

    def inside(p, a, b, c):
        def s(p1, p2, p3):
            return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])
        d1, d2, d3 = s(p, a, b), s(p, b, c), s(p, c, a)
        return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))
    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = poly[i0], poly[i1], poly[i2]
            if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) <= 1e-12:
                continue
            if any(inside(poly[j], a, b, c) for j in idx if j not in (i0, i1, i2)):
                continue
            out.append((i0, i1, i2))
            idx.pop(k)
            break
        else:
            break
    if len(idx) == 3:
        out.append(tuple(idx))
    return out


def prism_facets(poly_m: Sequence[Pt], z0: float, z1: float) -> List[str]:
    """Facetas STL (m) de un prisma cerrado, con las normales hacia fuera."""
    poly = _ccw([tuple(p) for p in poly_m])
    f: List[str] = []
    for i0, i1, i2 in _ear_triangles(poly):
        a, b, c = poly[i0], poly[i1], poly[i2]
        _tri(f, (a[0], a[1], z1), (b[0], b[1], z1), (c[0], c[1], z1))          # techo, normal +z
        _tri(f, (a[0], a[1], z0), (c[0], c[1], z0), (b[0], b[1], z0))          # suelo, normal −z
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        _tri(f, (a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1))
        _tri(f, (a[0], a[1], z0), (b[0], b[1], z1), (a[0], a[1], z1))
    return f


def box_facets(center: V3, normal: V3, w: float, h: float, depth: float) -> Tuple[List[str], List[str]]:
    """Caja de una rejilla (m): (facetas de la cara vista, facetas del resto). La cara vista está en ``center`` y
    mira a ``normal``; la caja va hacia atrás ``depth``."""
    n = _norm(normal)
    up = (0.0, 0.0, 1.0) if abs(n[2]) < 0.9 else (1.0, 0.0, 0.0)
    u = _norm(_cross(up, n))              # horizontal en la cara
    v = _cross(n, u)                      # vertical en la cara
    c = center

    def P(su, sv, sd):
        return tuple(c[i] + su * w / 2 * u[i] + sv * h / 2 * v[i] - sd * depth * n[i] for i in range(3))
    F = [P(-1, -1, 0), P(1, -1, 0), P(1, 1, 0), P(-1, 1, 0)]
    B = [P(-1, -1, 1), P(1, -1, 1), P(1, 1, 1), P(-1, 1, 1)]
    face: List[str] = []
    rest: List[str] = []
    _tri(face, F[0], F[1], F[2])
    _tri(face, F[0], F[2], F[3])
    _tri(rest, B[0], B[2], B[1])
    _tri(rest, B[0], B[3], B[2])
    for i in range(4):
        j = (i + 1) % 4
        _tri(rest, F[i], B[i], B[j])
        _tri(rest, F[i], B[j], F[j])
    return face, rest


def grille_level(cell: float, w: float, h: float) -> int:
    """Nivel de refinado para que la cara de la rejilla tenga al menos 4 celdas en su lado menor."""
    small = max(min(w, h), 20.0)
    return max(REFINE, min(MAX_LEVEL, math.ceil(math.log2(max(cell / (small / 4), 1.0)))))


def obstacle_level(cell: float, small: float) -> int:
    """Nivel de refinado para que el obstáculo más estrecho (pilar, viga) tenga 3 celdas de ancho (máx. 3)."""
    return max(1, min(3, math.ceil(math.log2(max(cell / (max(small, 50.0) / 3), 1.0)))))


def _solid(name, facets):
    return f"solid {name}\n" + "".join(facets) + f"endsolid {name}\n"


# ------------------------------------------------------------------ escritura del caso
HEADER = """/*--------------------------------*- C++ -*----------------------------------*\\
  Caso generado por RedAire (redaire-freecad): barrido del aire del garaje
\\*---------------------------------------------------------------------------*/
FoamFile
{{
    version     2.0;
    format      ascii;
    class       {cls};
    object      {obj};
}}
"""


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def patch_name(g: Grille) -> str:
    """Nombre de la boca de la rejilla en OpenFOAM (letras, cifras y _)."""
    import re
    return ("ext_" if g.kind == "extraccion" else "imp_") + re.sub(r"[^A-Za-z0-9_]", "_", g.name)


def opening_name(o: Opening) -> str:
    import re
    return "adm_" + re.sub(r"[^A-Za-z0-9_]", "_", o.name)


def write_case(inp: CfdInput, case_dir: str) -> Dict[str, object]:
    """Escribe el caso completo en ``case_dir`` (geometría STL, malla, contorno, solver, muestreo y Allrun).
    Devuelve un resumen: celdas de fondo, rejillas, caudales y avisos."""
    if not inp.zones:
        raise ValueError("Falta la zona de garaje de la planta (botón Zona de garaje)")
    m = 0.001
    z0 = inp.z_floor * m
    z1 = (inp.z_floor + inp.height) * m
    tri = os.path.join(case_dir, "constant", "triSurface")
    warnings: List[str] = []
    # dominio (paredes, suelo y techo de la zona)
    zf = []
    for zp in inp.zones:
        zf += prism_facets([(x * m, y * m) for x, y in zp], z0, z1)
    _w(os.path.join(tri, "garaje.stl"), _solid("garaje", zf))
    obst = []
    small = 1e9
    for o in inp.obstacles:
        lo, hi = max(o.z0, inp.z_floor) * m, min(o.z1, inp.z_floor + inp.height) * m
        if hi - lo > 0.01 and len(o.poly) >= 3:
            # que asome 5 cm por el suelo o el techo: sin caras coincidentes con las de la zona
            lo = lo - 0.05 if lo <= z0 + 1e-6 else lo
            hi = hi + 0.05 if hi >= z1 - 1e-6 else hi
            obst.append(_solid("o", prism_facets([(x * m, y * m) for x, y in o.poly], lo, hi)))
            xs_ = [x for x, _ in o.poly]
            ys_ = [y for _, y in o.poly]
            small = min(small, max(xs_) - min(xs_), max(ys_) - min(ys_), (hi - lo) * 1000)
    if obst:
        _w(os.path.join(tri, "obstaculos.stl"), "".join(obst))
    for g in inp.grilles:
        face, rest = box_facets(tuple(c * m for c in g.center), g.normal, g.w * m, g.h * m, GRILLE_DEPTH * m)
        _w(os.path.join(tri, patch_name(g) + ".stl"), _solid("cara", face) + _solid("caja", rest))
    for o in inp.openings:
        face, rest = box_facets(tuple(c * m for c in o.center), (1.0, 0.0, 0.0), o.w * m, o.h * m, 0.3)
        _w(os.path.join(tri, opening_name(o) + ".stl"), _solid("hueco", face + rest))
    # caja de fondo (blockMesh): la zona + 1 m
    xs = [x * m for zp in inp.zones for x, _ in zp]
    ys = [y * m for zp in inp.zones for _, y in zp]
    bx0, bx1, by0, by1 = min(xs) - 1.0, max(xs) + 1.0, min(ys) - 1.0, max(ys) + 1.0
    bz0, bz1 = z0 - 0.5, z1 + 0.5
    c = inp.cell * m
    nx, ny, nz = (max(1, math.ceil((b - a) / c)) for a, b in ((bx0, bx1), (by0, by1), (bz0, bz1)))
    # punto dentro del aire: el centro de la mayor celda de muestreo que no caiga en un obstáculo
    loc = _inside_point(inp, m)
    _w(os.path.join(case_dir, "system", "blockMeshDict"), HEADER.format(cls="dictionary", obj="blockMeshDict") + f"""
scale 1;
vertices
(
    ({bx0:.4f} {by0:.4f} {bz0:.4f}) ({bx1:.4f} {by0:.4f} {bz0:.4f}) ({bx1:.4f} {by1:.4f} {bz0:.4f}) ({bx0:.4f} {by1:.4f} {bz0:.4f})
    ({bx0:.4f} {by0:.4f} {bz1:.4f}) ({bx1:.4f} {by0:.4f} {bz1:.4f}) ({bx1:.4f} {by1:.4f} {bz1:.4f}) ({bx0:.4f} {by1:.4f} {bz1:.4f})
);
blocks ( hex (0 1 2 3 4 5 6 7) ({nx} {ny} {nz}) simpleGrading (1 1 1) );
edges ();
boundary
(
    fondo {{ type wall; faces ( (0 3 2 1) (4 5 6 7) (0 1 5 4) (2 3 7 6) (0 4 7 3) (1 2 6 5) ); }}
);
""")
    regions: List[str] = []           # refinado por distancia: pilares y vigas más estrechos que la celda
    geo, surf = ["        garaje.stl { type triSurfaceMesh; name garaje; }"], [
        "        garaje { level (0 1); patchInfo { type wall; } }"]
    if obst:
        geo.append("        obstaculos.stl { type triSurfaceMesh; name obstaculos; }")
        lo_ = obstacle_level(inp.cell, small)
        surf.append(f"        obstaculos {{ level ({lo_} {lo_}); patchInfo {{ type wall; }} }}")
        regions.append(f"        obstaculos {{ mode distance; levels (({c:.3f} {lo_})); }}")
    for g in inp.grilles:
        pn = patch_name(g)
        lv = grille_level(inp.cell, g.w, g.h)
        geo.append(f"        {pn}.stl {{ type triSurfaceMesh; name {pn}; regions {{ cara {{ name {pn}; }} "
                   f"caja {{ name {pn}_caja; }} }} }}")
        surf.append(f"        {pn} {{ level ({lv} {lv}); regions {{ cara {{ level ({lv} {lv}); "
                    f"patchInfo {{ type patch; }} }} caja {{ level ({lv} {lv}); patchInfo {{ type wall; }} }} }} }}")
    for o in inp.openings:
        on = opening_name(o)
        geo.append(f"        {on}.stl {{ type triSurfaceMesh; name {on}; regions {{ hueco {{ name {on}; }} }} }}")
        surf.append(f"        {on} {{ level ({REFINE} {REFINE}); patchInfo {{ type patch; }} }}")
    _w(os.path.join(case_dir, "system", "snappyHexMeshDict"),
       HEADER.format(cls="dictionary", obj="snappyHexMeshDict") + f"""
castellatedMesh true;
snap            true;
addLayers       false;
geometry
{{
{chr(10).join(geo)}
}}
castellatedMeshControls
{{
    maxLocalCells 2000000;
    maxGlobalCells 8000000;
    minRefinementCells 0;
    maxLoadUnbalance 0.10;
    nCellsBetweenLevels 2;
    features ();
    refinementSurfaces
    {{
{chr(10).join(surf)}
    }}
    resolveFeatureAngle 30;
    refinementRegions
    {{
{chr(10).join(regions)}
    }}
    locationInMesh ({loc[0]:.4f} {loc[1]:.4f} {loc[2]:.4f});
    allowFreeStandingZoneFaces true;
}}
snapControls
{{
    nSmoothPatch 3;
    tolerance 2.0;
    nSolveIter 50;
    nRelaxIter 5;
    nFeatureSnapIter 10;
    implicitFeatureSnap true;
    explicitFeatureSnap false;
    multiRegionFeatureSnap false;
}}
addLayersControls
{{
    relativeSizes true; layers {{}}; expansionRatio 1.0; finalLayerThickness 0.3; minThickness 0.1;
    nGrow 0; featureAngle 60; nRelaxIter 3; nSmoothSurfaceNormals 1; nSmoothNormals 3; nSmoothThickness 10;
    maxFaceThicknessRatio 0.5; maxThicknessToMedialRatio 0.3; minMedianAxisAngle 90; nBufferCellsNoExtrude 0;
    nLayerIter 50;
}}
meshQualityControls
{{
    maxNonOrtho 65; maxBoundarySkewness 20; maxInternalSkewness 4; maxConcave 80; minVol 1e-13;
    minTetQuality 1e-15; minArea -1; minTwist 0.02; minDeterminant 0.001; minFaceWeight 0.05;
    minVolRatio 0.01; minTriangleTwist -1; nSmoothScale 4; errorReduction 0.75;
}}
mergeTolerance 1e-6;
""")
    _write_fields(inp, case_dir)
    _write_system(inp, case_dir, z0)
    _w(os.path.join(case_dir, "Allrun"), """#!/bin/sh
# Caso de RedAire: malla, cálculo y muestreo. Se ejecuta en el entorno de OpenFOAM (el de CfdOF sirve).
cd "$(dirname "$0")" || exit 1
blockMesh > log.blockMesh 2>&1 || exit 1
snappyHexMesh -overwrite > log.snappyHexMesh 2>&1 || exit 1
checkMesh > log.checkMesh 2>&1
simpleFoam > log.simpleFoam 2>&1 || exit 1
touch redaire.foam
echo REDAIRE_FIN
""")
    try:
        os.chmod(os.path.join(case_dir, "Allrun"), 0o755)
    except OSError:
        pass
    _w(os.path.join(case_dir, "redaire.foam"), "")
    seeds = ["# RedAire: origen de las líneas de corriente (m): tipo x y z nx ny nz"]
    for g in inp.grilles:
        if g.kind != "extraccion":
            seeds.append("impulsion " + " ".join(f"{v:.4f}" for v in (*(c_ * m for c_ in g.center), *g.normal)))
    for o in inp.openings:
        seeds.append("natural " + " ".join(f"{v:.4f}" for v in (*(c_ * m for c_ in o.center), 1.0, 0.0, 0.0)))
    _w(os.path.join(case_dir, "redaire_semillas.txt"), "\n".join(seeds) + "\n")
    q_ext = sum(g.q for g in inp.grilles if g.kind == "extraccion")
    q_imp = sum(g.q for g in inp.grilles if g.kind != "extraccion")
    if q_ext <= 0:
        warnings.append("No hay rejillas de extracción en la planta: el caso no tendrá flujo")
    if q_imp > 0 and not inp.openings and q_imp > q_ext * 1.001:
        warnings.append("La aportación mecánica supera a la extracción y no hay admisión natural")
    if not inp.openings and q_imp < q_ext * 0.999:
        warnings.append("Sin admisión natural dibujada: el aire que falta no tiene por dónde entrar")
    return {"cells": nx * ny * nz, "grilles": len(inp.grilles), "openings": len(inp.openings),
            "q_ext": q_ext, "q_imp": q_imp, "warnings": warnings, "location": loc}


def _inside_point(inp: CfdInput, m: float) -> V3:
    """Punto del aire (m) para snappyHexMesh: en la zona, fuera de obstáculos y rejillas, a media altura."""
    from .gas_detection import _inside
    zp = inp.zones[0]
    xs = [p[0] for p in zp]
    ys = [p[1] for p in zp]
    z = inp.z_floor + inp.height * 0.37
    blocked = [o.poly for o in inp.obstacles if o.z0 - 1 <= z <= o.z1 + 1]
    for k in range(1, 40):
        for i in range(k):
            for j in range(k):
                x = min(xs) + (max(xs) - min(xs)) * (i + 0.5) / k + 1.7
                y = min(ys) + (max(ys) - min(ys)) * (j + 0.5) / k + 1.3
                if _inside((x, y), zp) and not any(_inside((x, y), b) for b in blocked) and \
                        all(math.dist((x, y), g.center[:2]) > 600 for g in inp.grilles):
                    return (x * m, y * m, z * m)
    return (sum(xs) / len(xs) * m, sum(ys) / len(ys) * m, z * m)


def _bc(cls, obj, internal, entries):
    body = "\n".join(f"    {k}\n    {{\n" + "".join(f"        {line}\n" for line in v) + "    }" for k, v in entries)
    return HEADER.format(cls=cls, obj=obj) + f"""
dimensions      {internal[0]};
internalField   {internal[1]};
boundaryField
{{
{body}
}}
"""


def _write_fields(inp: CfdInput, case_dir: str) -> None:
    ext = [g for g in inp.grilles if g.kind == "extraccion"]
    imp = [g for g in inp.grilles if g.kind != "extraccion"]
    U, p, k, eps, nut = [], [], [], [], []
    U.append(("wall", ["type noSlip;"]))
    for patches in (p, k, eps, nut):
        pass
    p.append(("wall", ["type zeroGradient;"]))
    k.append(("wall", ["type kqRWallFunction;", "value uniform 0.01;"]))
    eps.append(("wall", ["type epsilonWallFunction;", "value uniform 0.01;"]))
    nut.append(("wall", ["type nutkWallFunction;", "value uniform 0;"]))
    for g in ext:
        n = patch_name(g)
        U.append((n, ["type flowRateOutletVelocity;", f"volumetricFlowRate constant {g.q / 3600:.6g};",
                      "value uniform (0 0 0);"]))
        p.append((n, ["type zeroGradient;"]))
        k.append((n, ["type zeroGradient;"]))
        eps.append((n, ["type zeroGradient;"]))
        nut.append((n, ["type calculated;", "value uniform 0;"]))
    for g in imp:
        n = patch_name(g)
        U.append((n, ["type flowRateInletVelocity;", f"volumetricFlowRate constant {g.q / 3600:.6g};",
                      "value uniform (0 0 0);"]))
        p.append((n, ["type zeroGradient;"]))
        k.append((n, ["type turbulentIntensityKineticEnergyInlet;", "intensity 0.05;", "value uniform 0.01;"]))
        eps.append((n, ["type turbulentMixingLengthDissipationRateInlet;", "mixingLength 0.05;",
                        "value uniform 0.01;"]))
        nut.append((n, ["type calculated;", "value uniform 0;"]))
    for o in inp.openings:
        n = opening_name(o)
        U.append((n, ["type pressureInletOutletVelocity;", "value uniform (0 0 0);"]))
        p.append((n, ["type totalPressure;", "p0 uniform 0;", "value uniform 0;"]))
        k.append((n, ["type inletOutlet;", "inletValue uniform 0.01;", "value uniform 0.01;"]))
        eps.append((n, ["type inletOutlet;", "inletValue uniform 0.01;", "value uniform 0.01;"]))
        nut.append((n, ["type calculated;", "value uniform 0;"]))
    if not inp.openings:                     # sin admisión: la presión necesita una referencia (pRef)
        pass
    z = os.path.join(case_dir, "0")
    _w(os.path.join(z, "U"), _bc("volVectorField", "U", ("[0 1 -1 0 0 0 0]", "uniform (0 0 0)"), U))
    _w(os.path.join(z, "p"), _bc("volScalarField", "p", ("[0 2 -2 0 0 0 0]", "uniform 0"), p))
    _w(os.path.join(z, "k"), _bc("volScalarField", "k", ("[0 2 -2 0 0 0 0]", "uniform 0.01"), k))
    _w(os.path.join(z, "epsilon"), _bc("volScalarField", "epsilon", ("[0 2 -3 0 0 0 0]", "uniform 0.01"), eps))
    _w(os.path.join(z, "nut"), _bc("volScalarField", "nut", ("[0 2 -1 0 0 0 0]", "uniform 0"), nut))


def sample_points(inp: CfdInput) -> List[V3]:
    """Puntos de muestreo (mm) a 1,7 m del suelo cada metro dentro de la zona y fuera de pilares."""
    from .gas_detection import _inside
    z = inp.z_floor + SAMPLE_H
    out = []
    for zp in inp.zones:
        xs = [p[0] for p in zp]
        ys = [p[1] for p in zp]
        y = min(ys) + SAMPLE_STEP / 2
        while y < max(ys):
            x = min(xs) + SAMPLE_STEP / 2
            while x < max(xs):
                if _inside((x, y), zp) and not any(o.z0 <= z <= o.z1 and _inside((x, y), o.poly)
                                                   for o in inp.obstacles):
                    out.append((x, y, z))
                x += SAMPLE_STEP
            y += SAMPLE_STEP
    return out


def _write_system(inp: CfdInput, case_dir: str, z0: float) -> None:
    s = os.path.join(case_dir, "system")
    _w(os.path.join(case_dir, "redaire_muestreo.txt"),
       f"# RedAire: altura de muestreo (m) y paso (m)\n{(inp.z_floor + SAMPLE_H) / 1000:.4f} {SAMPLE_STEP / 1000:.3f}\n")
    _w(os.path.join(s, "controlDict"), HEADER.format(cls="dictionary", obj="controlDict") + f"""
application     simpleFoam;
startFrom       latestTime;
startTime       0;
stopAt          endTime;
endTime         {inp.iterations};
deltaT          1;
writeControl    timeStep;
writeInterval   {inp.iterations};
purgeWrite      1;
writeFormat     ascii;
writePrecision  6;
writeCompression off;
timeFormat      general;
timePrecision   6;
runTimeModifiable true;
""")
    _w(os.path.join(s, "fvSchemes"), HEADER.format(cls="dictionary", obj="fvSchemes") + """
ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; grad(U) cellLimited Gauss linear 1; }
divSchemes
{
    default none;
    div(phi,U) bounded Gauss linearUpwind grad(U);
    div(phi,k) bounded Gauss upwind;
    div(phi,epsilon) bounded Gauss upwind;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear limited corrected 0.5; }
interpolationSchemes { default linear; }
snGradSchemes { default limited corrected 0.5; }
wallDist { method meshWave; }
""")
    ref = "" if inp.openings else "    pRefCell 0;\n    pRefValue 0;\n"
    _w(os.path.join(s, "fvSolution"), HEADER.format(cls="dictionary", obj="fvSolution") + f"""
solvers
{{
    p {{ solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.05; }}
    "(U|k|epsilon)" {{ solver smoothSolver; smoother symGaussSeidel; tolerance 1e-7; relTol 0.1; }}
}}
SIMPLE
{{
    nNonOrthogonalCorrectors 1;
    consistent yes;
{ref}    residualControl {{ p 1e-4; U 1e-5; "(k|epsilon)" 1e-5; }}
}}
relaxationFactors
{{
    equations {{ U 0.7; ".*" 0.7; }}
}}
""")
    _w(os.path.join(case_dir, "constant", "transportProperties"),
       HEADER.format(cls="dictionary", obj="transportProperties") + "\ntransportModel Newtonian;\nnu 1.5e-05;\n")
    _w(os.path.join(case_dir, "constant", "turbulenceProperties"),
       HEADER.format(cls="dictionary", obj="turbulenceProperties") +
       "\nsimulationType RAS;\nRAS\n{\n    RASModel kEpsilon;\n    turbulence on;\n    printCoeffs on;\n}\n")
    _w(os.path.join(s, "decomposeParDict"), HEADER.format(cls="dictionary", obj="decomposeParDict") +
       "\nnumberOfSubdomains 1;\nmethod scotch;\n")


# ------------------------------------------------------------------ resultados
@dataclass
class Result:
    points: List[Tuple[float, float, float]]           # (x mm, y mm, |U| m/s)
    slow_m2: float
    total_m2: float
    v_mean: float
    fast_m2: float = 0.0
    v_max: float = 0.0
    iterations: Optional[int] = None
    converged: Optional[bool] = None


def _foam_list(path):
    """Lee una lista ascii de OpenFOAM (points, faces, owner, neighbour o el internalField de un campo)."""
    import re
    txt = open(path, encoding="utf-8", errors="replace").read()
    if "internalField" in txt:
        txt = txt[txt.index("internalField"):]
        m = re.match(r"internalField\s+uniform\s+\(([^)]*)\)", txt)
        if m:
            return ("uniform", tuple(float(v) for v in m.group(1).split()))
    m = re.search(r"\n(\d+)\s*\n\(", txt)
    if not m:
        return []
    n = int(m.group(1))
    body = txt[m.end():]
    return n, body


def _read_points(path):
    n, body = _foam_list(path)
    import re
    vals = re.findall(r"\(([-\d.eE+]+) ([-\d.eE+]+) ([-\d.eE+]+)\)", body)
    return [(float(a), float(b), float(c)) for a, b, c in vals[:n]]


def _read_faces(path):
    n, body = _foam_list(path)
    import re
    return [tuple(int(v) for v in f.split()) for f in re.findall(r"\d+\(([\d ]+)\)", body)[:n]]


def _read_labels(path):
    n, body = _foam_list(path)
    return [int(v) for v in body[:body.index(")")].split()][:n]


def cell_centres(case_dir: str):
    """Centros aproximados de las celdas (m): media de los centros de sus caras (polyMesh ascii)."""
    pm = os.path.join(case_dir, "constant", "polyMesh")
    pts = _read_points(os.path.join(pm, "points"))
    faces = _read_faces(os.path.join(pm, "faces"))
    own = _read_labels(os.path.join(pm, "owner"))
    nei = _read_labels(os.path.join(pm, "neighbour"))
    ncell = max(max(own), max(nei, default=0)) + 1
    acc = [[0.0, 0.0, 0.0, 0] for _ in range(ncell)]
    for i, f in enumerate(faces):
        cx = sum(pts[k][0] for k in f) / len(f)
        cy = sum(pts[k][1] for k in f) / len(f)
        cz = sum(pts[k][2] for k in f) / len(f)
        for c in ((own[i], nei[i]) if i < len(nei) else (own[i],)):
            a = acc[c]
            a[0] += cx
            a[1] += cy
            a[2] += cz
            a[3] += 1
    return [(a[0] / a[3], a[1] / a[3], a[2] / a[3]) for a in acc]


def latest_time(case_dir: str) -> Optional[str]:
    """Carpeta del último tiempo escrito (sin contar 0)."""
    best = None
    for t in os.listdir(case_dir):
        try:
            v = float(t)
        except ValueError:
            continue
        if v > 0 and os.path.exists(os.path.join(case_dir, t, "U")) and (best is None or v > best[0]):
            best = (v, t)
    return best[1] if best else None


def read_result(case_dir: str, slow: float = SLOW_V, fast: float = FAST_V) -> Optional[Result]:
    """Velocidad a 1,7 m del suelo del último tiempo: celdas cuyo centro está a esa altura (± media celda de la
    más fina que haya allí), agrupadas en cuadros de 1 m. None si el caso no ha terminado. Lee los ficheros de
    OpenFOAM directamente (sin function objects, que no van igual en todas las versiones)."""
    t = latest_time(case_dir)
    if t is None:
        return None
    try:
        zh, step = (float(v) for v in open(os.path.join(case_dir, "redaire_muestreo.txt")).read().split()[-2:])
    except (OSError, ValueError):
        return None
    U = _foam_list(os.path.join(case_dir, t, "U"))
    cc = cell_centres(case_dir)
    if isinstance(U, tuple) and U and U[0] == "uniform":
        vel = [U[1]] * len(cc)
    else:
        n, body = U
        import re
        vel = [(float(a), float(b), float(c)) for a, b, c in
               re.findall(r"\(([-\d.eE+]+) ([-\d.eE+]+) ([-\d.eE+]+)\)", body)[:n]]
    if len(vel) != len(cc):
        return None
    dz = min((abs(c[2] - zh) for c in cc), default=1.0) + 0.3
    bins: Dict[Tuple[int, int], List[float]] = {}
    for c, u in zip(cc, vel):
        if abs(c[2] - zh) <= dz:
            key = (math.floor(c[0] / step), math.floor(c[1] / step))
            bins.setdefault(key, []).append(math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2))
    if not bins:
        return None
    pts = [((i + 0.5) * step * 1000, (j + 0.5) * step * 1000, sum(v) / len(v)) for (i, j), v in bins.items()]
    cell = step * step
    slow_n = sum(1 for p in pts if p[2] < slow)
    res = Result(pts, slow_n * cell, len(pts) * cell, sum(p[2] for p in pts) / len(pts),
                 sum(1 for p in pts if p[2] > fast) * cell, max(p[2] for p in pts))
    log = os.path.join(case_dir, "log.simpleFoam")
    if os.path.exists(log):
        import re
        txt = open(log, encoding="utf-8", errors="replace").read()
        its = re.findall(r"^Time = (\d+)", txt, re.M)
        res.iterations = int(its[-1]) if its else None
        res.converged = "SIMPLE solution converged" in txt
    return res


def throw_check(grilles: Sequence[Grille], zones: Sequence[Sequence[Pt]], obstacles: Sequence[Prism] = ()):
    """Alcance de las rejillas de impulsión frente al recorrido libre delante de ellas (hasta el contorno de la zona
    o un obstáculo a su altura): [(rejilla, alcance m, recorrido libre m, aviso)]. Alcance mayor que el recorrido:
    el chorro choca; mucho menor (< 50 %, criterio RedAire): no barre hasta el fondo."""
    from .gas_detection import _inside
    out = []
    for g in grilles:
        if g.kind == "extraccion" or not g.throw:
            continue
        n = _norm((g.normal[0], g.normal[1], 0.0))
        if abs(n[0]) + abs(n[1]) < 1e-6:
            continue
        free = 0.0
        step = 250.0
        x, y = g.center[0], g.center[1]
        while free < 60000:
            x += n[0] * step
            y += n[1] * step
            if not any(_inside((x, y), z) for z in zones):
                break
            if any(o.z0 <= g.center[2] <= o.z1 and _inside((x, y), o.poly) for o in obstacles):
                break
            free += step
        free /= 1000
        if g.throw > free:
            msg = "el chorro llega al muro u obstáculo de enfrente"
        elif g.throw < 0.5 * free:
            msg = "no llega a la mitad del recorrido: barrido pobre al fondo"
        else:
            msg = "bien"
        out.append((g.name, g.throw, free, msg))
    return out


# ------------------------------------------------------------------ progreso del cálculo
STAGES = (("log.blockMesh", "Malla de fondo (blockMesh)", 0.02),
          ("log.snappyHexMesh", "Malla ajustada a la geometría (snappyHexMesh)", 0.15),
          ("log.checkMesh", "Comprobando la malla (checkMesh)", 0.16),
          ("log.simpleFoam", "Calculando el aire (simpleFoam)", 1.0))


def _tail(path: str, n: int = 20000) -> str:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - n))
            return f.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


def end_time(case_dir: str) -> int:
    import re
    m = re.search(r"\nendTime\s+(\d+)", _tail(os.path.join(case_dir, "system", "controlDict"), 100000))
    return int(m.group(1)) if m else ITERATIONS


@dataclass
class Progress:
    stage: str                     # texto de la fase
    fraction: float                # 0-1
    iteration: Optional[int] = None
    residuals: Dict[str, float] = field(default_factory=dict)
    done: bool = False
    error: str = ""
    total: Optional[int] = None    # iteraciones previstas


def progress(case_dir: str) -> Progress:
    """Fase, avance (0-1), iteración y residuos iniciales de la última iteración, leyendo los log.* del caso."""
    import re
    allrun = _tail(os.path.join(case_dir, "log.Allrun"))
    if "REDAIRE_FIN" in allrun:
        return Progress("Terminado", 1.0, done=True)
    current = None
    for i, (log, label, top) in enumerate(STAGES):
        if os.path.exists(os.path.join(case_dir, log)):
            current = i
    if current is None:
        return Progress("Arrancando OpenFOAM", 0.0)
    log, label, top = STAGES[current]
    lo = STAGES[current - 1][2] if current else 0.0
    txt = _tail(os.path.join(case_dir, log))
    err = re.search(r"--> FOAM FATAL (?:IO )?ERROR.*?(?:\n\n|$)", txt, re.S)
    if err:
        return Progress(label, lo, error=err.group(0).strip()[:600])
    if log != "log.simpleFoam":
        frac = lo + (top - lo) * (0.5 if log == "log.snappyHexMesh" and "Snapping" in txt else 0.2)
        return Progress(label, frac)
    its = re.findall(r"^Time = (\d+)", txt, re.M)
    it = int(its[-1]) if its else 0
    res: Dict[str, float] = {}
    block = txt[txt.rfind("\nTime = "):] if its else ""
    for name, v in re.findall(r"Solving for (\w+), Initial residual = ([-\d.eE+]+)", block):
        res[name] = float(v)
    n = end_time(case_dir) or 1
    return Progress(label, lo + (top - lo) * min(it / n, 1.0), it, res, total=n)


# ------------------------------------------------------------------ campo de velocidad para dibujar
def read_field(case_dir: str):
    """(centros de celda en m, velocidades en m/s) del último tiempo, o None."""
    import re
    t = latest_time(case_dir)
    if t is None:
        return None
    U = _foam_list(os.path.join(case_dir, t, "U"))
    cc = cell_centres(case_dir)
    if isinstance(U, tuple) and U and U[0] == "uniform":
        vel = [U[1]] * len(cc)
    else:
        n, body = U
        vel = [(float(a), float(b), float(c)) for a, b, c in
               re.findall(r"\(([-\d.eE+]+) ([-\d.eE+]+) ([-\d.eE+]+)\)", body)[:n]]
    if len(vel) != len(cc):
        return None
    return cc, vel


class Grid:
    """Velocidad media por cubos de ``step`` m (la celda de fondo): sirve para cortes, flechas y líneas de
    corriente. Un cubo sin celdas es muro u obstáculo."""

    def __init__(self, cc, vel, step: float = CELL_MM / 1000.0):
        self.step = step
        acc: Dict[Tuple[int, int, int], List[float]] = {}
        for c, u in zip(cc, vel):
            key = (math.floor(c[0] / step), math.floor(c[1] / step), math.floor(c[2] / step))
            a = acc.setdefault(key, [0.0, 0.0, 0.0, 0])
            a[0] += u[0]
            a[1] += u[1]
            a[2] += u[2]
            a[3] += 1
        self.v = {k: (a[0] / a[3], a[1] / a[3], a[2] / a[3]) for k, a in acc.items()}
        ks = list(self.v)
        self.lo = tuple(min(k[i] for k in ks) for i in range(3)) if ks else (0, 0, 0)
        self.hi = tuple(max(k[i] for k in ks) for i in range(3)) if ks else (0, 0, 0)

    def at(self, p) -> Optional[V3]:
        """Velocidad interpolada (trilineal entre centros de cubo) en p (m); None fuera del aire."""
        s = self.step
        fx, fy, fz = p[0] / s - 0.5, p[1] / s - 0.5, p[2] / s - 0.5
        i, j, k = math.floor(fx), math.floor(fy), math.floor(fz)
        if (i + (1 if fx - i >= 0.5 else 0), j + (1 if fy - j >= 0.5 else 0),
                k + (1 if fz - k >= 0.5 else 0)) not in self.v:
            return None                                   # el cubo del punto no tiene aire
        tx, ty, tz = fx - i, fy - j, fz - k
        sx = sy = sz = sw = 0.0
        for di, wx in ((0, 1 - tx), (1, tx)):
            for dj, wy in ((0, 1 - ty), (1, ty)):
                for dk, wz in ((0, 1 - tz), (1, tz)):
                    u = self.v.get((i + di, j + dj, k + dk))
                    w = wx * wy * wz
                    if u is None or w <= 0:
                        continue
                    sx += u[0] * w
                    sy += u[1] * w
                    sz += u[2] * w
                    sw += w
        if sw <= 1e-9:
            return None
        return (sx / sw, sy / sw, sz / sw)

    def plane(self, axis: int, value: float):
        """Cubos cortados por el plano axis = value (m): [(centro m, |U| m/s)]."""
        kk = math.floor(value / self.step)
        out = []
        for key, u in self.v.items():
            if key[axis] == kk:
                c = tuple((key[i] + 0.5) * self.step for i in range(3))
                out.append((c, math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2)))
        return out


def arrows(grid: Grid, z: float, every: float = 2.0):
    """Flechas en planta a la altura z (m), cada ``every`` m: [(x, y, ux, uy, |U|)] (m, m/s)."""
    out = []
    n = max(1, round(every / grid.step))
    for i in range(grid.lo[0], grid.hi[0] + 1, n):
        for j in range(grid.lo[1], grid.hi[1] + 1, n):
            p = ((i + 0.5) * grid.step, (j + 0.5) * grid.step, z)
            u = grid.at(p)
            if u is None:
                continue
            out.append((p[0], p[1], u[0], u[1], math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2)))
    return out


def _trace(grid: Grid, p, sign: float, h: float, max_len: float, v_stop: float):
    pts = []
    run = 0.0
    while run < max_len:
        u = grid.at(p)
        if u is None:
            break
        sp = math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2)
        if sp < v_stop:
            break
        pts.append((p, sp))
        mid = tuple(p[i] + sign * 0.5 * h * u[i] / sp for i in range(3))
        um = grid.at(mid)
        if um is None:
            break
        spm = math.sqrt(um[0] ** 2 + um[1] ** 2 + um[2] ** 2)
        if spm < v_stop:
            break
        p = tuple(p[i] + sign * h * um[i] / spm for i in range(3))
        run += h
    return pts


def seeds(case_dir: str, grid: Grid, z: float, every: float = 4.0):
    """Orígenes de las líneas de corriente (m): delante de cada rejilla de impulsión y hueco de admisión, y una
    malla cada ``every`` m a la altura z."""
    out = []
    try:
        for line in open(os.path.join(case_dir, "redaire_semillas.txt"), encoding="utf-8"):
            parts = line.split()
            if len(parts) != 7 or parts[0].startswith("#"):
                continue
            x, y, zz, nx, ny, nz = (float(v) for v in parts[1:])
            d = 0.6 if parts[0] == "impulsion" else -0.6          # los huecos naturales: hacia dentro
            for o in (-0.2, 0.0, 0.2):
                q = (x + nx * d + (ny * o), y + ny * d - (nx * o), zz + nz * d)
                if grid.at(q) is not None:
                    out.append(q)
                else:
                    q = (x - nx * d + (ny * o), y - ny * d - (nx * o), zz - nz * d)
                    if grid.at(q) is not None:
                        out.append(q)
    except OSError:
        pass
    n = max(1, round(every / grid.step))
    for i in range(grid.lo[0], grid.hi[0] + 1, n):
        for j in range(grid.lo[1], grid.hi[1] + 1, n):
            p = ((i + 0.5) * grid.step, (j + 0.5) * grid.step, z)
            if grid.at(p) is not None:
                out.append(p)
    return out


def streamlines(grid: Grid, starts, h: float = 0.25, max_len: float = 80.0, v_stop: float = 0.02,
                limit: int = 250):
    """Líneas de corriente (RK2 sobre la malla de cubos) hacia delante y hacia atrás desde cada origen:
    [[(punto m, |U| m/s), ...]]. Se descartan las de menos de 1 m."""
    out = []
    for p in starts[:limit]:
        back = _trace(grid, p, -1.0, h, max_len, v_stop)
        fwd = _trace(grid, p, 1.0, h, max_len, v_stop)
        line = list(reversed(back[1:])) + fwd
        if len(line) * h >= 1.0:
            out.append(line)
    return out
