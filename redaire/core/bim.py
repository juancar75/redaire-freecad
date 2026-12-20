# SPDX-License-Identifier: GPL-3.0-or-later
"""Elementos BIM de una red calculada (sin FreeCAD): tipo IFC, nombre y propiedades.

La GUI (gui/bim.py) crea con esto un componente BIM de FreeCAD por elemento (IfcType y
IfcProperties) y el exportador IFC de FreeCAD los escribe como IfcDuctSegment, IfcDuctFitting,
IfcAirTerminal, IfcDamper... con el conjunto de propiedades ``RedAire_Calculo``. Después,
``redaire/ifc_post.py`` agrupa cada circuito en un IfcDistributionSystem y pone el tipo
predefinido (BEND, TRANSITION, GRILLE...), que FreeCAD no escribe.

Todas las propiedades salen del cálculo; lo que esté PENDIENTE se escribe como "PENDIENTE".
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from .. import __version__
from .model import DAMPER_TYPES, SYSTEM_LABELS

PSET = "RedAire_Calculo"

# Tipo de red -> IfcDistributionSystemEnum (IFC4)
SYSTEM_ENUM = {"impulsion": "VENTILATION", "retorno": "VENTILATION", "admision": "VENTILATION",
               "extraccion": "EXHAUST", "expulsion": "EXHAUST"}

# Tipo de terminal de RedAire -> IfcAirTerminalTypeEnum
TERMINAL_ENUM = {"difusor": "DIFFUSER", "difusor lineal": "DIFFUSER", "rejilla": "GRILLE", "boca": "REGISTER",
                 "toma exterior": "LOUVRE", "salida exterior": "USERDEFINED"}

# Familia de ventilador -> IfcFanTypeEnum (según la descripción de cada catálogo)
FAN_ENUM = {"S&P CVHT": "CENTRIFUGALFORWARDCURVED",   # "centrífugo de álabes hacia adelante"
            "S&P CHGT": "TUBEAXIAL"}                  # "helicoidales tubulares"


NEG_REAL = "IfcReal:"      # prefijo de un IfcReal negativo escrito como texto (ver BimElement.ifc_properties)


@dataclass
class BimElement:
    """Un elemento para el modelo BIM."""
    key: tuple                       # ('seg', id) | ('fit', índice del plan 3D) | ('term', id) | ('fan',) | ('rec', nombre)
    ifc_type: str                    # valor de IfcType en FreeCAD: 'Duct Segment', 'Duct Fitting'...
    name: str
    predefined: str = "NOTDEFINED"   # tipo predefinido IFC4 (lo escribe ifc_post)
    circuits: List[str] = field(default_factory=list)
    props: Dict[str, Tuple[str, object]] = field(default_factory=dict)   # nombre -> (tipo IFC, valor)

    @property
    def category(self) -> str:
        """Categoría de color (core/colors.py): conducto, difusor, rejilla, toma, compuerta, equipo."""
        from .colors import ifc_category
        cls = "Ifc" + self.ifc_type.replace(" ", "")
        tipo = self.props.get("Tipo", ("", ""))[1] if self.ifc_type == "Air Terminal" else ""
        modelo = self.props.get("Modelo", ("", ""))[1] if self.ifc_type == "Air Terminal" else ""
        return ifc_category(cls, self.predefined, str(tipo or ""), str(modelo or ""))

    def ifc_properties(self) -> Dict[str, str]:
        """Formato de la propiedad IfcProperties de FreeCAD: 'Pset;;TipoIfc;;valor'."""
        out = {"TipoPredefinido": f"{PSET};;IfcLabel;;{self.predefined}"}
        for k, (t, v) in self.props.items():
            if v is None:
                t, v = "IfcLabel", "PENDIENTE"
            if t == "IfcReal":
                v = f"{float(v):.4g}"
                if float(v) < 1e-9 and float(v) != 0:
                    # el exportador de FreeCAD escribe 0 en todo IfcReal menor que 1e-9 (también los negativos):
                    # va como texto marcado y ifc_post lo vuelve a poner como IfcReal
                    t, v = "IfcLabel", f"{NEG_REAL}{v}"
            if v == "-" and k in ("Puertos", "Conexiones"):
                continue
            out[k] = f"{PSET};;{t};;{v}"
        return out


def _fit_cover(out, i, name, settings, res, circ):
    """Aislamiento de la pieza fit{i} (dibujado en gui.objects.fitting_insulation)."""
    if getattr(settings, "duct_type", "sin_aislar") in ("sin_aislar", "climaver"):
        return
    from .insulation import DUCT_TYPES, MATERIALS, POSITION
    e = float(getattr(settings, "insulation_mm", 0.0) or 0.0) or \
        max((x.insulation_mm or 0.0 for x in res.segments.values()), default=0.0)
    if e <= 0:
        return
    m = MATERIALS.get(settings.insulation_material, {})
    pi = _common(settings, "Aislamiento")
    pi.update({"Cubre": ("IfcLabel", f"fit{i}"), "TipoConducto": ("IfcLabel", DUCT_TYPES[settings.duct_type]),
               "Posicion": ("IfcLabel", POSITION.get(settings.duct_type, "-")),
               "MaterialAislante": ("IfcLabel", m.get("label", settings.insulation_material)),
               "Espesor_aislamiento_mm": _num(e),
               "Nota": ("IfcLabel", "superficie: ver la medición UNE 92315 de piezas")})
    out.append(BimElement(("ins", f"fit{i}"), "Covering", f"Aislamiento {name}", "INSULATION", [circ], pi))


_UNE_CAT = {"BEND": ("codo",), "TRANSITION": ("reduccion", "transformacion"), "OBSTRUCTION": ("tapa",)}


def _une_cat(kind: str) -> str:
    """Tipo IFC de una pieza de la medición UNE (core/measure_une): codo → BEND, reducción → TRANSITION, tapa →
    OBSTRUCTION y el resto de piezas de derivación (bifurcación, te, cruz, injerto, cuello, pantalón) → JUNCTION."""
    for cat, kinds in _UNE_CAT.items():
        if any(kind.startswith(k) for k in kinds):
            return cat
    return "JUNCTION"


def _une_props(pieces) -> Dict[str, Tuple[str, object]]:
    """Medición UNE de las piezas de un elemento: norma, m² (UNE 100716) o ml (UNE 100717) y qué piezas."""
    if not pieces:
        return {}
    out = {"Medicion_norma": ("IfcLabel", " + ".join(sorted({p.norm for p in pieces}))),
           "Medicion_piezas": ("IfcLabel", "; ".join(f"{p.kind} {p.size}" for p in pieces)[:250])}
    m2 = [p for p in pieces if p.unit == "m2"]
    ml = [p for p in pieces if p.unit == "ml"]
    if m2:
        out["Superficie_UNE_m2"] = ("IfcReal", round(sum(p.s for p in m2), 3))
    if ml:
        out["Longitud_UNE_ml"] = ("IfcReal", round(sum(p.s for p in ml), 3))
    return out


def _num(v):
    """('IfcReal', v) o PENDIENTE si v es None."""
    return ("IfcReal", v) if v is not None else ("IfcLabel", None)


def _common(settings, element_type: str) -> Dict[str, Tuple[str, object]]:
    """Propiedades comunes: circuito, tipo de red, planta, programa."""
    return {"Circuito": ("IfcLabel", settings.circuit_label or "-"),
            "TipoRed": ("IfcLabel", SYSTEM_LABELS.get(settings.system, settings.system)),
            "SistemaIfc": ("IfcLabel", SYSTEM_ENUM.get(settings.system, "VENTILATION")),
            "Planta": ("IfcLabel", settings.floor or "-"),
            "Elemento": ("IfcLabel", element_type),
            "Programa": ("IfcLabel", f"RedAire {__version__}")}


def network_elements(net, res, plan3d, settings) -> List[BimElement]:
    """Elementos BIM de una red: tramos, piezas especiales y terminales (el ventilador aparte)."""
    out: List[BimElement] = []
    circ = settings.circuit_label
    pc = settings.pressure_class
    une = list(getattr(getattr(res, "une", None), "pieces", []) or [])
    seg_pieces: Dict[str, list] = {}
    for p in une:
        if p.kind in ("recto", "tubo") or (p.kind == "tapa" and p.ref in res.segments):
            seg_pieces.setdefault(p.ref, []).append(p)
    fit_pieces = [p for p in une if p.ref in res.fittings]
    used: set = set()
    ins_lines = list(getattr(res, "ins_lines", []) or [])
    is_cv = getattr(settings, "duct_type", "") == "climaver"
    for sid, sg in plan3d.segments.items():
        s = res.segments[sid]
        if sg.length < 1.0:
            continue
        flexible = (s.material or "") == "flexible"
        props = _common(settings, "Tramo")
        props.update({"Tramo": ("IfcLabel", sid), "Seccion": ("IfcLabel", s.section.label()),
                      "Forma": ("IfcLabel", s.section.shape), "Material": ("IfcLabel", s.material),
                      "Caudal_m3h": _num(s.q), "Velocidad_ms": _num(s.v), "Friccion_Pa_m": _num(s.r),
                      "Longitud_m": _num(s.length), "DP_tramo_Pa": _num(s.dp_total),
                      "Espesor_mm": _num(s.thickness), "Fuente_espesor": ("IfcLabel", s.thickness_src or "-"),
                      "ClasePresion_Pa": _num(pc), "Estanquidad": ("IfcLabel", settings.leak_class),
                      "MedidaFijada": ("IfcLabel", "sí" if getattr(s, "locked", False) else "no")})
        lk = getattr(s, "lock", "")
        if lk:                                       # qué bloqueó el técnico (como EasyDuct)
            props["Bloqueo"] = ("IfcLabel", {"ancho": "ancho bloqueado", "alto": "alto bloqueado"}.get(
                lk, "medida bloqueada"))
        if getattr(s.section, "n", 1) > 1:           # pantalón: n conductos iguales en paralelo
            props["Pantalon"] = ("IfcLabel", f"{s.section.n} conductos en paralelo de {s.section.single().label()}")
        try:
            za, zb = net.nodes[s.n_from].xyz[2], net.nodes[s.n_to].xyz[2]
            if abs(za - zb) > 0.5 * max(s.length * 1000.0, 1.0):
                props["Montante"] = ("IfcLabel", f"sí, de {min(za, zb):.0f} a {max(za, zb):.0f} mm")
        except Exception:
            pass
        if getattr(s, "size_src", ""):
            props["Origen_medida"] = ("IfcLabel", s.size_src)
        if flexible or (getattr(settings, "duct_type", "") == "climaver" and s.climaver_m2 > 0):
            props.pop("Espesor_mm")                     # espesor de chapa: no aplica (panel o flexible)
            props.pop("Fuente_espesor")
        if getattr(settings, "duct_type", "") == "climaver" and s.climaver_m2 > 0:
            from .climaver import outer_dims, product
            pr = product(settings.climaver)
            ao, bo = outer_dims(s.section.a, s.section.b, pr["e"])
            props.update({"TipoConducto": ("IfcLabel", "CLIMAVER"), "Producto": ("IfcLabel", pr["label"]),
                          "Espesor_panel_mm": _num(pr["e"]), "Conductividad_W_mK": _num(pr["lambda"]),
                          "ReaccionFuego": ("IfcLabel", pr["fire"]),
                          "Medida_exterior": ("IfcLabel", f"{ao:g}x{bo:g}"),
                          "Superficie_UNE92315_m2": _num(round(s.climaver_m2, 2))})
        props.update(_une_props([p for p in seg_pieces.get(sid, []) if p.kind != "tapa"]))
        out.append(BimElement(("seg", sid), "Duct Segment", f"{sid} {s.section.label()}",
                              "FLEXIBLESEGMENT" if flexible else "RIGIDSEGMENT", [circ], props))
    # aislamiento de cada tramo: IfcCovering INSULATION unido al conducto (ifc_post: IfcRelCoversBldgElements)
    if getattr(settings, "duct_type", "sin_aislar") not in ("sin_aislar", "climaver"):
        from .insulation import DUCT_TYPES, MATERIALS, POSITION
        m = MATERIALS.get(settings.insulation_material, {})
        for sid, sg in plan3d.segments.items():
            s = res.segments[sid]
            if sg.length < 1.0 or not s.insulation_mm:
                continue
            props = _common(settings, "Aislamiento")
            props.update({"Cubre": ("IfcLabel", sid), "TipoConducto": ("IfcLabel", DUCT_TYPES[settings.duct_type]),
                          "Posicion": ("IfcLabel", POSITION.get(settings.duct_type, "-")),
                          "MaterialAislante": ("IfcLabel", m.get("label", settings.insulation_material)),
                          "Espesor_aislamiento_mm": _num(s.insulation_mm),
                          "Conductividad_W_mK": _num(m.get("lambda")), "Densidad_kg_m3": _num(m.get("density")),
                          "Superficie_m2": _num(round(s.insulation_m2, 2)),
                          "Fuente_espesor": ("IfcLabel", s.insulation_src or "elegido"),
                          "Nota": ("IfcLabel", "λ y densidad representativos: VERIFICAR con la ficha")})
            out.append(BimElement(("ins", sid), "Covering", f"Aislamiento {sid} {s.section.label()}",
                                  "INSULATION", [circ], props))
    calc = list(res.fittings.values())
    names = {"codo": ("Codo", "BEND"), "reduccion": ("Reducción", "TRANSITION"), "derivacion": ("Derivación", "JUNCTION"),
             "embocadura": ("Embocadura de rejilla", "TRANSITION")}
    for i, g in enumerate(plan3d.fittings):
        kind = g.kind
        if kind == "compuerta":
            out.append(_damper_element(i, g, calc, settings))
            continue
        if kind == "embocadura" and g.subtype == "máquina":
            mm = getattr(res, "machine_mouth", None) or {}
            props = _common(settings, "Embocadura a máquina")
            props.update({"Nudo": ("IfcLabel", g.node), "Pieza": ("IfcLabel", f"fit{i}"),
                          "Entrada": ("IfcLabel", g.section_in.label()), "Salida": ("IfcLabel", g.section_out.label()),
                          "Largo_mm": _num(round(mm["len"]) if mm else None), "K": _num(mm.get("k")),
                          "DP_Pa": _num(mm.get("dp")), "Fuente_K": ("IfcLabel", mm.get("src") or "-"),
                          "Fuente_boca": ("IfcLabel", mm.get("boca_src") or "-")})
            name = f"Embocadura a máquina {g.section_in.label()}→{g.section_out.label()}"
            out.append(BimElement(("fit", i), "Duct Fitting", name, "TRANSITION", [circ], props))
            _fit_cover(out, i, name, settings, res, circ)
            continue
        if kind == "embocadura":
            tr = next((t for t in res.terminals.values() if t.node == g.node and t.emb_size), None)
            props = _common(settings, "Embocadura de rejilla")
            props.update({"Nudo": ("IfcLabel", g.node), "Pieza": ("IfcLabel", f"fit{i}"),
                          "Entrada": ("IfcLabel", g.section_in.label()), "Salida": ("IfcLabel", g.section_out.label()),
                          "Largo_mm": _num(round(tr.emb_len) if tr else None),
                          "Rejilla": ("IfcLabel", f"{tr.name} {tr.model} {tr.size}" if tr else "-"),
                          "K": _num(tr.emb_k if tr else None), "DP_Pa": _num(tr.emb_dp if tr else None),
                          "Fuente_K": ("IfcLabel", tr.emb_src if tr else "-")})
            name = f"Embocadura {tr.name if tr else g.node} {g.section_in.label()}→{g.section_out.label()}"
            out.append(BimElement(("fit", i), "Duct Fitting", name, "TRANSITION", [circ], props))
            _fit_cover(out, i, name, settings, res, circ)
            continue
        match = [f for f in calc if f.node == g.node and f.kind == kind]
        pant = kind == "reduccion" and g.section_out is not None and \
            (getattr(g.section_in, "n", 1) > 1) != (getattr(g.section_out, "n", 1) > 1)
        if pant:                                     # pantalón (UNE 100716 3.12): bifurcación, no transición
            match = [f for f in calc if f.node == g.node and f.kind == "pantalon"]
        f = match[0] if match else None
        label, predefined = ("Pantalón", "JUNCTION") if pant else names[kind]
        if kind == "codo" and g.subtype == "flexible":    # curva hecha con el propio conducto flexible
            label = "Curva de flexible"
        props = _common(settings, label)
        props.update({"Nudo": ("IfcLabel", g.node),
                      "Entrada": ("IfcLabel", g.section_in.label()),
                      "Salida": ("IfcLabel", (g.section_out or g.section_in).label())})
        if kind == "codo":
            props.update({"Angulo_grados": _num(round(g.angle_deg, 1)), "Radio_eje_mm": _num(round(g.radius))})
            if g.note:
                props["Nota"] = ("IfcLabel", g.note)
        if kind == "reduccion" and not pant:          # concéntrica o excéntrica (eje guía en una cara)
            exc = (g.subtype or "").startswith("excéntrica")
            props["Forma_reduccion"] = ("IfcLabel", "excéntrica" if exc else "concéntrica")
            if exc:
                props["Cara_recta"] = ("IfcLabel", g.subtype.split("cara de ", 1)[-1].replace(" recta", ""))
        if kind == "derivacion":
            for j, e in enumerate(g.branch_elbows or [], 1):   # pieza de cada ramal: codo de 90° o zapato
                props[f"Ramal{j}_pieza"] = ("IfcLabel", f"{'zapato' if e.kind == 'zapato' else 'codo'} → {e.seg_out}"
                                            + (f" ({e.note})" if e.note else ""))
            for j, fb in enumerate(match, 1):         # una K por camino (paso recto y ramales)
                props.update({f"Camino{j}": ("IfcLabel", f"{fb.path} → {fb.seg_out} {fb.size_out}"),
                              f"Camino{j}_K": _num(fb.k), f"Camino{j}_DP_Pa": _num(fb.dp),
                              f"Camino{j}_fuente": ("IfcLabel", fb.source or "-")})
        elif f is not None:
            props.update({"K": _num(f.k), "DP_Pa": _num(f.dp), "Fuente_K": ("IfcLabel", f.source or "-")})
            if f.detail:
                props["Fabricacion"] = ("IfcLabel", f.detail)
        props["Pieza"] = ("IfcLabel", f"fit{i}")
        # material y medición UNE de la pieza (las piezas de la medición en ese nudo y de su tipo IFC)
        s_in = res.segments.get(f.seg_in) if f is not None else None
        if s_in is None:                             # p. ej. la reducción tras una te: el tramo que llega al nudo
            s_in = next((x for x in res.segments.values() if x.n_to == g.node), None)
        if s_in is not None and s_in.material:
            props["Material"] = ("IfcLabel", s_in.material)
        if kind == "codo" and g.subtype == "flexible":
            props["Material"] = ("IfcLabel", "flexible")
            props["Radio_minimo_RITE_mm"] = _num(round(g.section_in.a))   # RITE IT 1.3.4.2.10.3: radio ≥ Ø
        node_ids = {x.id for x in calc if x.node == g.node}
        mine = [p for p in fit_pieces if p.ref in node_ids and id(p) not in used and _une_cat(p.kind) == predefined]
        used.update(id(p) for p in mine)
        props.update(_une_props(mine))
        if is_cv:                                    # CLIMAVER: UNE 92315 por ejes + lo que añade la pieza
            extra = [ln for ln in ins_lines if ln.ref in node_ids and id(ln) not in used and
                     _une_cat(ln.kind) == predefined]
            used.update(id(ln) for ln in extra)
            if extra:
                props["Correccion_UNE92315_m2"] = ("IfcReal", round(sum(ln.m2 for ln in extra), 3))
                props["Medicion_norma"] = ("IfcLabel", "UNE 92315:2022 (sobre la medición por ejes del tramo)")
        name = f"{label} {g.node} {g.section_in.label()}"
        out.append(BimElement(("fit", i), "Duct Fitting", name, predefined, [circ], props))
        _fit_cover(out, i, name, settings, res, circ)
    from .measure_une import capped_ends
    for sid, node in capped_ends(net, res):             # tapas de los extremos cerrados (IfcDuctFitting OBSTRUCTION)
        s = res.segments[sid]
        if sid not in plan3d.segments or s.section is None:
            continue
        props = _common(settings, "Tapa")
        props.update({"Tramo": ("IfcLabel", sid), "Nudo": ("IfcLabel", node),
                      "Seccion": ("IfcLabel", s.section.label()), "Material": ("IfcLabel", s.material or "-")})
        props.update(_une_props([p for p in seg_pieces.get(sid, []) if p.kind == "tapa"]))
        out.append(BimElement(("tapa", sid), "Duct Fitting", f"Tapa {sid} {s.section.label()}", "OBSTRUCTION",
                              [circ], props))
    for r in getattr(res, "registros", []) or []:       # core/registros.py (UNE-EN 12097)
        if not r.a:
            continue
        props = _common(settings, "Registro de inspección y limpieza")
        props.update({"TipoUsuario": ("IfcLabel", "ACCESSPANEL"), "Tramo": ("IfcLabel", r.seg),
                      "Posicion_m": _num(r.pos_m), "Abertura_mm": ("IfcLabel", r.size),
                      "Cara": ("IfcLabel", r.face), "Conducto": ("IfcLabel", r.duct or "-"),
                      "Aislado": ("IfcLabel", "sí" if r.insulated else "no"),
                      "Motivo": ("IfcLabel", r.reason), "Fuente": ("IfcLabel", r.note or "-")})
        if r.seg in res.segments and res.segments[r.seg].material:
            props["Material"] = ("IfcLabel", res.segments[r.seg].material)
        out.append(BimElement(("reg", r.id), "Duct Fitting", f"Registro {r.id} {r.size} en {r.seg}",
                              "USERDEFINED", [circ], props))
    for tid, t in res.terminals.items():
        term = net.terminals.get(tid)
        kind = term.kind if term else "difusor"
        enum = "LOUVRE" if (t.model or "").startswith("koolair_210") else TERMINAL_ENUM.get(kind, "NOTDEFINED")
        props = _common(settings, "Terminal")
        props.update({"Terminal": ("IfcLabel", t.name), "Tipo": ("IfcLabel", kind),
                      "Modelo": ("IfcLabel", t.model), "Medida": ("IfcLabel", t.size or "-"),
                      "Caudal_m3h": _num(t.q), "DP_terminal_Pa": _num(t.dp_terminal),
                      "DP_total_Pa": _num(t.dp_total), "Exceso_a_regular_Pa": _num(t.imbalance),
                      "LwA_dBA": _num(t.lwa), "Critico": ("IfcLabel", "sí" if t.critical else "no"),
                      "Fuente": ("IfcLabel", t.dp_source or "-")})
        out.append(BimElement(("term", tid), "Air Terminal", f"{t.name} {t.model if t.model != 'manual' else kind}",
                              enum, [circ], props))
    return out


def _damper_element(i, g, calc, settings) -> BimElement:
    """Compuerta en línea (IfcDamper) con su tipo predefinido y la ΔP de catálogo del usuario."""
    f = next((f for f in calc if f.node == g.node and f.kind == "adicional" and f.subtype == g.subtype), None)
    props = _common(settings, "Compuerta")
    props.update({"Nudo": ("IfcLabel", g.node), "Tipo": ("IfcLabel", g.subtype),
                  "Descripcion": ("IfcLabel", g.name or "-"), "Seccion": ("IfcLabel", g.section_in.label()),
                  "DP_Pa": _num(f.dp if f else None), "Fuente_DP": ("IfcLabel", f.source if f else "-"),
                  "Caudal_m3h": _num(f.q_in if f else None),
                  "Largo_mm": _num(round(math.dist(g.start, g.end))),
                  "Fuente_largo": ("IfcLabel", "catálogo (usuario)" if not g.note else "representativo")})
    if f is not None and f.k is not None:              # ΔP calculada con SMACNA 14-18
        props["K"] = _num(f.k)
    return BimElement(("fit", i), "Damper", f"{g.subtype.capitalize()} {g.node} {g.section_in.label()}",
                      DAMPER_TYPES.get(g.subtype, "NOTDEFINED"), [settings.circuit_label], props)


def fan_element(res, settings, label: str) -> BimElement:
    """Ventilador de la red (de catálogo o manual con su ΔP requerida)."""
    fs = getattr(res, "fan_selection", None)
    props = _common(settings, "Ventilador")
    props.update({"Caudal_m3h": _num(res.q_total), "DP_requerida_Pa": _num(res.fan_dp_required)})
    enum = "NOTDEFINED"
    if fs is not None:
        enum = FAN_ENUM.get(fs.family, "NOTDEFINED")
        props.update({"Fabricante_serie": ("IfcLabel", fs.family), "Modelo": ("IfcLabel", fs.model or "-"),
                      "Ajuste": ("IfcLabel", fs.setting or "-"), "P_disponible_Pa": _num(fs.available),
                      "Margen_Pa": _num(fs.margin), "Motor_kW": _num(fs.motor_kw),
                      "Comprobacion": ("IfcLabel", fs.status)})
    snd = getattr(res, "fan_sound", None)
    if snd is not None and snd.lwa:
        for side, vals in snd.lwa.items():
            key = {"aspiracion": "Aspiracion", "descarga": "Descarga", "radiado": "Radiado"}.get(side, side)
            props[f"LwA_{key}_dBA"] = _num(round(snd.total_a(side), 1))
            props[f"LwA_{key}_63_8000Hz"] = ("IfcLabel", "/".join(f"{v:.0f}" for v in vals))
        props["Ruido_fuente"] = ("IfcLabel", f"{snd.status}: {snd.source}")
    fc = getattr(res, "fancoil", None)
    c = getattr(fc, "cooling", None) if fc is not None else None
    if c:                                         # frío del fancoil al caudal de la red (tablas del fabricante)
        props.update({"Frio_total_kW": _num(round(c["total_kw"], 2)), "Frio_sensible_kW": _num(round(c["sensible_kw"], 2)),
                      "Agua_fria_l_h": _num(round(c["agua_l_h"])), "DP_agua_kPa": _num(round(c["dp_kpa"], 1)),
                      "Condiciones_frio": ("IfcLabel", f"aire {c['aire']} °C, agua {c['agua']} °C ({c['fuente']})")})
    h = getattr(fc, "heating", None) if fc is not None else None
    if h:
        props.update({"Calor_kW": _num(round(h["kw"], 2)), "Agua_caliente_l_h": _num(round(h["agua_l_h"])),
                      "DP_agua_calor_kPa": _num(round(h["dp_kpa"], 1)),
                      "Condiciones_calor": ("IfcLabel", f"aire {h['aire']} °C, agua {h['agua']} °C ({h['fuente']})")})
    return BimElement(("fan",), "Fan", label, enum, [settings.circuit_label], props)


def recovery_element(rec, label: str, circuits: List[str]) -> BimElement:
    """Recuperador de calor: pertenece a los cuatro circuitos que une."""
    props = {"Elemento": ("IfcLabel", "Recuperador"), "Programa": ("IfcLabel", f"RedAire {__version__}"),
             "Circuito": ("IfcLabel", " | ".join(circuits)),
             "Fabricante_serie": ("IfcLabel", rec.family), "Modelo": ("IfcLabel", rec.model or "-"),
             "Comprobacion": ("IfcLabel", rec.status)}
    for side, fc in rec.fans.items():
        pre = "Imp" if side == "impulsion" else "Ext"
        props.update({f"{pre}_filtros": ("IfcLabel", fc.filters), f"{pre}_caudal_m3h": _num(fc.q),
                      f"{pre}_DP_necesaria_Pa": _num(fc.required), f"{pre}_P_disponible_Pa": _num(fc.available),
                      f"{pre}_margen_Pa": _num(fc.margin)})
    return BimElement(("rec", label), "Air To Air Heat Recovery", label, "NOTDEFINED", list(circuits), props)


# ------------------------------------------------------------------ garaje y accesorios en línea
def garage_element(kind: str, name: str, data: Dict[str, object]) -> BimElement:
    """Elemento BIM de un objeto de garaje o accesorio: «co», «central_co», «cuadro», «bomberos», «natural» o
    «silenciador», y también «zona» (IfcSpace), «viga» y «pilar» (solo los dibujados en RedAire). ``data``: propiedades a escribir (texto o número)."""
    spec = {
        "co": ("Sensor", "COSENSOR", "Detector de CO"),
        "co_no2": ("Sensor", "GASSENSOR", "Detector de CO y NO2"),
        "panel_alarma": ("Alarm", "SIREN", "Panel de alarma óptico-acústico «Atmósfera peligrosa - No acceder»"),
        "central_co": ("Controller", "NOTDEFINED", "Central de detección de CO"),
        "cuadro": ("Electric Distribution Board", "SWITCHBOARD", "Cuadro de mando de ventiladores"),
        "bomberos": ("Electric Distribution Board", "SWITCHBOARD", "Cuadro de bomberos (extracción de humos)"),
        "natural": ("Air Terminal", "LOUVRE", "Rejilla de admisión natural"),
        "silenciador": ("Duct Silencer", "ROUND", "Silenciador circular"),
        "zona": ("Space", "INTERNAL", "Zona de garaje (aparcamiento)"),
        "local": ("Space", "INTERNAL", "Local de zonas comunes (ventilación CTE DB-HS 3 / RITE)"),
        "local_vivienda": ("Space", "INTERNAL", "Local de vivienda (ventilación CTE DB-HS 3, tabla 2.1)"),
        "viga": ("Beam", "BEAM", "Viga dibujada en RedAire (descuelgue)"),
        "pilar": ("Column", "COLUMN", "Pilar dibujado en RedAire"),
    }[kind]
    el = BimElement((kind, name), spec[0], name, spec[1])
    el.props["Descripcion"] = ("IfcLabel", spec[2])
    for k, v in data.items():
        if v in (None, ""):
            continue
        el.props[k] = ("IfcReal", float(v)) if isinstance(v, (int, float)) and not isinstance(v, bool) \
            else ("IfcLabel", str(v))
    return el
