# SPDX-License-Identifier: GPL-3.0-or-later
"""Dónde está cada IFC: origen, norte, unidades y cotas, para que los de Revit, ArchiCAD y otros casen entre sí.

Cada programa guarda las coordenadas en un sitio distinto:

* **colocación del IfcSite**: Revit pone ahí las coordenadas compartidas y el giro al norte real cuando se exporta con
  ellas; ArchiCAD, el punto topográfico si se le pide. La geometría «del mundo» del IFC ya las lleva sumadas;
* **IfcMapConversion** (IFC4) o su equivalente para IFC2X3, los conjuntos ``ePSet_MapConversion``: el paso de las
  coordenadas del IFC a las reales (UTM…), sin tocar la geometría;
* **TrueNorth**: solo dice hacia dónde está el norte; no mueve nada.

Por eso el mismo edificio puede llegar junto al origen en un archivo y a 400 km, y girado, en otro. :class:`Marco` recoge
lo que dice un archivo y :func:`encaja` da la colocación del segundo para que caiga sobre el primero: prueba las
coordenadas reales, las del archivo y el origen de proyecto, y dice por cuál ha casado (o que no casa).

Todo en mm y grados. Las colocaciones son un giro en planta y un desplazamiento (:class:`Pose`): un IfcSite inclinado no se
admite y se avisa. Python puro, salvo :func:`marco_de` (ifcopenshell).
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Tuple

Pt = Tuple[float, float]

CERCA = 500000.0          # mm: dos planos del mismo edificio tienen sus centros a menos de esto (criterio RedAire)
LEJOS = 1000000.0         # mm: más allá, el origen del IfcSite son coordenadas reales y no un retranqueo del edificio
TOL_COTA = 10.0           # mm: diferencia de cota entre archivos que se avisa


@dataclass
class Pose:
    """Giro en planta (grados) y desplazamiento (mm): q = R · p + (x, y, z)."""
    giro: float = 0.0
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def aplica(self, p: Pt) -> Pt:
        a = math.radians(self.giro)
        c, s = math.cos(a), math.sin(a)
        return p[0] * c - p[1] * s + self.x, p[0] * s + p[1] * c + self.y

    def por(self, o: "Pose") -> "Pose":
        """Primero ``o`` y luego esta."""
        x, y = self.aplica((o.x, o.y))
        return Pose(_grados(self.giro + o.giro), x, y, self.z + o.z)

    def inversa(self) -> "Pose":
        a = math.radians(-self.giro)
        c, s = math.cos(a), math.sin(a)
        return Pose(_grados(-self.giro), -(self.x * c - self.y * s), -(self.x * s + self.y * c), -self.z)

    def es_nula(self) -> bool:
        return abs(self.giro) < 1e-7 and math.hypot(self.x, self.y) < 0.01 and abs(self.z) < 0.01


def _grados(g: float) -> float:
    """Entre -180 y 180."""
    return (g + 180.0) % 360.0 - 180.0


@dataclass
class Marco:
    """Lo que un IFC dice de su posición. ``sitio``: colocación del IfcSite (ya sumada a la geometría). ``mapa``: paso a
    coordenadas reales (None si no lo trae), con ``crs`` (nombre, descripción…)."""
    programa: str = ""
    esquema: str = ""
    unidad: str = ""                       # unidad de longitud del archivo, solo para decirla
    sitio: Pose = field(default_factory=Pose)
    mapa: Optional[Pose] = None
    factor: float = 1.0                    # factor de escala de la proyección (UTM: 0,9996…); no se aplica
    crs: Dict[str, str] = field(default_factory=dict)
    norte: Optional[List[float]] = None    # TrueNorth (x, y)
    emplazamiento: Dict[str, object] = field(default_factory=dict)    # nombre, guid, latitud, longitud, elevacion
    avisos: List[str] = field(default_factory=list)

    @property
    def real(self) -> Pose:
        """De las coordenadas del archivo a las reales."""
        return self.mapa or Pose()

    def a_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def de_dict(cls, d: dict) -> "Marco":
        d = dict(d)
        d["sitio"] = Pose(**d.get("sitio") or {})
        d["mapa"] = Pose(**d["mapa"]) if d.get("mapa") else None
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})

    def frase(self) -> str:
        """«Autodesk Revit 2024, en pies; con coordenadas reales (IfcSite a 417622,3 · 78714,0 m, girado 26,05°)»."""
        t = self.programa or "programa sin identificar"
        if self.unidad:
            t += f", en {self.unidad}"
        s = self.sitio
        if math.hypot(s.x, s.y) > LEJOS:
            t += f"; con coordenadas reales en el emplazamiento ({s.x / 1000:.1f} · {s.y / 1000:.1f} m"
            t += f", girado {s.giro:.2f}°)" if abs(s.giro) > 0.005 else ")"
        elif not s.es_nula():
            t += f"; emplazamiento a {s.x / 1000:.2f} · {s.y / 1000:.2f} m del origen"
            t += f" y girado {s.giro:.2f}°" if abs(s.giro) > 0.005 else ""
        if self.mapa is not None:
            t += f"; georreferenciado{' en ' + self.crs['Name'] if self.crs.get('Name') else ''}"
            t += f" ({self.mapa.x / 1000:.1f} · {self.mapa.y / 1000:.1f} m)"
        elif s.es_nula():
            t += "; sin coordenadas reales"
        return t


@dataclass
class Encaje:
    """Colocación de un archivo en el modelo y por qué. ``por``: primero, real, archivo, proyecto o nada (no casa)."""
    pose: Pose
    por: str
    texto: str = ""
    separacion: float = 0.0


@dataclass
class Referencia:
    """Un plano IFC ya colocado en el modelo. ``pose``: del archivo al modelo; ``centro``: del plano, en el modelo."""
    marco: Marco
    pose: Pose
    centro: Pt
    nombre: str = ""


PORQUE = {"real": "por sus coordenadas reales", "archivo": "porque comparten el origen del archivo",
          "proyecto": "por el origen de proyecto (cada archivo tiene su emplazamiento en un sitio)"}


def encaja(m: Marco, centro: Pt, ref: Optional[Referencia] = None) -> Encaje:
    """Cómo colocar en el modelo un plano con marco ``m`` y centro ``centro`` (coordenadas del archivo).

    Sin referencia, el plano va respecto a su origen de proyecto (se quita la colocación del IfcSite): junto al origen y
    sin girar, como lo dibujó el arquitecto; si aun así queda lejos, se centra. Con referencia, la colocación que lo
    deja sobre ella."""
    if ref is None:
        p = m.sitio.inversa()
        x, y = p.aplica(centro)
        if math.hypot(x, y) > LEJOS * 10:                       # el propio dibujo está lejos del origen de proyecto
            p = Pose(0.0, -round(x / 1000.0) * 1000.0, -round(y / 1000.0) * 1000.0).por(p)
        return Encaje(p, "primero")
    opciones = []
    if m.mapa is not None and ref.marco.mapa is not None or _lejos(m) != _lejos(ref.marco) and (
            m.mapa is not None or ref.marco.mapa is not None):
        opciones.append(("real", ref.pose.por(ref.marco.real.inversa()).por(m.real)))
    opciones.append(("archivo", ref.pose))
    opciones.append(("proyecto", ref.pose.por(ref.marco.sitio).por(m.sitio.inversa())))
    hechas = []
    for por, pose in opciones:
        x, y = pose.aplica(centro)
        hechas.append(Encaje(pose, por, "", math.hypot(x - ref.centro[0], y - ref.centro[1])))
    cerca = [e for e in hechas if e.separacion <= CERCA]
    if cerca:
        # las coordenadas reales mandan; entre el origen del archivo y el de proyecto, el que deja los planos más encima
        e = cerca[0] if cerca[0].por == "real" else min(cerca, key=lambda e: round(e.separacion))
        e.texto = f"Encajado con {ref.nombre} {PORQUE[e.por]}."
        return e
    mejor = min(hechas, key=lambda e: e.separacion)
    mejor.por = "nada"
    mejor.texto = (f"Ojo: este IFC no cuadra con {ref.nombre}: queda a {_km(mejor.separacion)} se mire por sus "
                   "coordenadas reales, las del archivo o el origen de proyecto.")
    return mejor


def _lejos(m: Marco) -> bool:
    return math.hypot(m.sitio.x, m.sitio.y) > LEJOS


def _km(mm: float) -> str:
    return f"{mm / 1e6:.1f} km" if mm >= 1e6 else f"{mm / 1000:.0f} m"


def aviso_cota(z_modelo: float, cota: float, planta: str, otra: str) -> str:
    """Aviso si, según los dos archivos, el suelo de la planta no está a la cota que tiene en el proyecto ("" si cuadra)."""
    d = z_modelo - cota
    if abs(d) <= TOL_COTA:
        return ""
    return (f"Ojo con las cotas: respecto a {otra}, este IFC pone el suelo a {z_modelo:.0f} mm y {planta} está a {cota:.0f} mm "
            f"(diferencia {d:+.0f} mm). Mira cuál es la buena.")


# ---------------------------------------------------------------- lectura y escritura (ifcopenshell)
_UNIDADES = ((1.0, "mm"), (10.0, "cm"), (1000.0, "m"), (25.4, "pulgadas"), (304.8, "pies"))


def _num(v, omision=0.0) -> float:
    try:
        return float(getattr(v, "wrappedValue", v))
    except (TypeError, ValueError):
        return omision


def _pose_de(f, colocacion, k: float) -> Tuple[Pose, bool]:
    """(Pose en mm de una IfcObjectPlacement, si es vertical)."""
    import ifcopenshell.util.placement as up
    if colocacion is None:
        return Pose(), True
    m = up.get_local_placement(colocacion)
    recta = abs(float(m[2][2]) - 1.0) < 1e-6
    return Pose(math.degrees(math.atan2(float(m[1][0]), float(m[0][0]))), float(m[0][3]) * k, float(m[1][3]) * k,
                float(m[2][3]) * k), recta


def _mapa_de(f, k: float):
    """(datos de la conversión a coordenadas reales, del CRS), de IfcMapConversion o de los conjuntos de IFC2X3."""
    mapa, crs = {}, {}
    if f.schema != "IFC2X3":
        for c in f.by_type("IfcMapConversion"):
            mapa = {n: getattr(c, n, None) for n in ("Eastings", "Northings", "OrthogonalHeight", "XAxisAbscissa",
                                                     "XAxisOrdinate", "Scale")}
            t = c.TargetCRS
            if t is not None:
                crs = {n: str(getattr(t, n)) for n in ("Name", "Description", "GeodeticDatum", "VerticalDatum",
                                                       "MapProjection", "MapZone") if getattr(t, n, None)}
                u = getattr(t, "MapUnit", None)
                if u is not None:
                    from ifcopenshell.util import unit as uu
                    try:
                        crs["_unidad"] = str(1000.0 * uu.convert(1.0, getattr(u, "Prefix", None), u.Name, None, "METRE"))
                    except Exception:
                        pass
            break
    if not mapa:
        for ps in f.by_type("IfcPropertySet"):
            n = (ps.Name or "").upper()
            if n in ("EPSET_MAPCONVERSION", "EPSET_PROJECTEDCRS"):
                d = {p.Name: getattr(p.NominalValue, "wrappedValue", None) for p in ps.HasProperties or ()
                     if p.is_a("IfcPropertySingleValue")}
                if n.endswith("CONVERSION"):
                    mapa = d
                else:
                    crs = {a: str(v) for a, v in d.items() if v not in (None, "")}
                    u = crs.pop("MapUnit", "").upper()
                    if "MET" in u:
                        crs["_unidad"] = "1.0" if "MILLI" in u else "1000.0"
    return mapa, crs


def marco_de(f) -> Marco:
    """Lee de un IFC abierto dónde está."""
    import ifcopenshell.util.unit
    k = ifcopenshell.util.unit.calculate_unit_scale(f) * 1000.0
    m = Marco(esquema=str(f.schema), unidad=next((n for v, n in _UNIDADES if abs(k / v - 1.0) < 1e-4), f"unidades de {k:g} mm"))
    for a in f.by_type("IfcApplication"):
        m.programa = str(a.ApplicationFullName or "").strip()
        break
    sitios = f.by_type("IfcSite")
    if sitios:
        s = sitios[0]
        m.sitio, recta = _pose_de(f, s.ObjectPlacement, k)
        if not recta:
            m.avisos.append("El emplazamiento (IfcSite) de este IFC está inclinado: solo tengo en cuenta su giro en planta.")
        m.emplazamiento = {"nombre": s.Name or "", "guid": s.GlobalId}
        for n, a in (("latitud", s.RefLatitude), ("longitud", s.RefLongitude)):
            if a:
                m.emplazamiento[n] = [int(v) for v in a]
        if s.RefElevation is not None:
            m.emplazamiento["elevacion"] = float(s.RefElevation) * k
    for c in f.by_type("IfcGeometricRepresentationContext"):
        if c.is_a() != "IfcGeometricRepresentationContext":
            continue
        if m.norte is None and c.TrueNorth is not None:
            r = [float(v) for v in c.TrueNorth.DirectionRatios[:2]]
            if math.hypot(*r) > 1e-9:
                m.norte = r
        o = getattr(getattr(c, "WorldCoordinateSystem", None), "Location", None)
        if c.ContextType == "Model" and o is not None and max(abs(float(v)) for v in o.Coordinates) > 1e-6:
            m.avisos.append("El contexto de este IFC tiene su propio origen (WorldCoordinateSystem) y cada visor lo trata a su "
                            "manera: comprueba que quede en su sitio.")
    mapa, crs = _mapa_de(f, k)
    if mapa:
        u = float(crs.pop("_unidad", k))
        ax, ay = _num(mapa.get("XAxisAbscissa"), 1.0), _num(mapa.get("XAxisOrdinate"), 0.0)
        giro = math.degrees(math.atan2(ay, ax)) if math.hypot(ax, ay) > 1e-9 else 0.0
        m.mapa = Pose(giro, _num(mapa.get("Eastings")) * u, _num(mapa.get("Northings")) * u,
                      _num(mapa.get("OrthogonalHeight")) * u)
        f_ = _num(mapa.get("Scale"), 1.0) * u / k
        if abs(f_ - 1.0) < 0.01:
            m.factor = f_
        elif mapa.get("Scale") is not None and abs(_num(mapa.get("Scale"), 1.0) - 1.0) > 0.01:
            m.avisos.append(f"La escala de la georreferenciación de este IFC no cuadra con sus unidades ({f_:g}): no la uso.")
    m.crs = {a: v for a, v in crs.items() if not a.startswith("_")}
    return m


_LEIDOS: Dict[tuple, Marco] = {}


def leer(path: str) -> Marco:
    """Marco de un archivo IFC (se guarda el último resultado de cada archivo)."""
    import os

    import ifcopenshell
    key = (path, os.path.getmtime(path))
    if key not in _LEIDOS:
        _LEIDOS[key] = marco_de(ifcopenshell.open(path))
    return _LEIDOS[key]


def escribe(f, datos: dict) -> None:
    """Lleva un IFC recién exportado (modelo junto al origen) al sitio del de arquitectura.

    ``datos``: ``pose`` (del modelo al archivo de arquitectura, dict de :class:`Pose`) y ``marco`` (su :class:`Marco`, dict).
    El IfcSite toma esa colocación y todo cuelga de él; si la arquitectura trae georreferenciación (IfcMapConversion o
    los conjuntos de IFC2X3), se escribe la misma, y el mismo norte."""
    import ifcopenshell.guid
    import ifcopenshell.util.unit
    pose, m = Pose(**datos["pose"]), Marco.de_dict(datos["marco"])
    k = ifcopenshell.util.unit.calculate_unit_scale(f) * 1000.0
    owner = (f.by_type("IfcOwnerHistory") or [None])[0]
    proyecto = f.by_type("IfcProject")[0]
    edificios = f.by_type("IfcBuilding")
    sitio = (f.by_type("IfcSite") or [None])[0]
    if sitio is None:
        emp = m.emplazamiento
        usados = {r.GlobalId for r in f.by_type("IfcRoot")}
        gid = str(emp.get("guid") or "")
        sitio = f.create_entity("IfcSite", GlobalId=gid if gid and gid not in usados else ifcopenshell.guid.new(),
                                OwnerHistory=owner, Name=str(emp.get("nombre") or "Emplazamiento"), CompositionType="ELEMENT")
        for rel in list(f.by_type("IfcRelAggregates")):             # el edificio pasa del proyecto al emplazamiento
            if rel.RelatingObject == proyecto and any(o in edificios for o in rel.RelatedObjects):
                resto = [o for o in rel.RelatedObjects if o not in edificios]
                if resto:
                    rel.RelatedObjects = resto
                else:
                    f.remove(rel)
        f.createIfcRelAggregates(ifcopenshell.guid.new(), owner, None, None, proyecto, [sitio])
        if edificios:
            f.createIfcRelAggregates(ifcopenshell.guid.new(), owner, None, None, sitio, edificios)
    emp = m.emplazamiento
    if emp.get("guid") and emp["guid"] not in {r.GlobalId for r in f.by_type("IfcRoot")}:
        sitio.GlobalId = emp["guid"]
        sitio.Name = emp.get("nombre") or sitio.Name
    if emp.get("latitud") and emp.get("longitud"):
        sitio.RefLatitude, sitio.RefLongitude = tuple(emp["latitud"]), tuple(emp["longitud"])
    if emp.get("elevacion") is not None:
        sitio.RefElevation = float(emp["elevacion"]) / k
    a = math.radians(pose.giro)
    ejes = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((pose.x / k, pose.y / k, pose.z / k)),
                                       f.createIfcDirection((0.0, 0.0, 1.0)),
                                       f.createIfcDirection((math.cos(a), math.sin(a), 0.0)))
    raices = [p for p in f.by_type("IfcLocalPlacement") if p.PlacementRelTo is None]
    propio = sitio.ObjectPlacement
    nuevo = f.createIfcLocalPlacement(None, ejes)
    sitio.ObjectPlacement = nuevo
    for p in raices:
        p.PlacementRelTo = nuevo
    if propio is not None and not f.get_inverse(propio):
        f.remove(propio)
    for b in edificios:
        if b.ObjectPlacement is None:
            b.ObjectPlacement = f.createIfcLocalPlacement(nuevo, f.createIfcAxis2Placement3D(
                f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None))
    contextos = [c for c in f.by_type("IfcGeometricRepresentationContext") if c.is_a() == "IfcGeometricRepresentationContext"]
    for c in contextos:
        if m.norte:
            c.TrueNorth = f.createIfcDirection(tuple(m.norte))
    if m.mapa is not None and contextos and f.schema != "IFC2X3" and not f.by_type("IfcMapConversion"):
        metro = f.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")
        crs = f.create_entity("IfcProjectedCRS", Name=m.crs.get("Name") or "Sin nombre en el IFC de arquitectura", MapUnit=metro,
                              **{n: m.crs[n] for n in ("Description", "GeodeticDatum", "VerticalDatum", "MapProjection",
                                                       "MapZone") if m.crs.get(n)})
        g = math.radians(m.mapa.giro)
        f.create_entity("IfcMapConversion", SourceCRS=next((c for c in contextos if c.ContextType == "Model"), contextos[0]),
                        TargetCRS=crs, Eastings=m.mapa.x / 1000.0, Northings=m.mapa.y / 1000.0,
                        OrthogonalHeight=m.mapa.z / 1000.0, XAxisAbscissa=math.cos(g), XAxisOrdinate=math.sin(g),
                        Scale=m.factor * k / 1000.0)
