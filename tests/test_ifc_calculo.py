# SPDX-License-Identifier: GPL-3.0-or-later
"""El IFC lleva los datos del cálculo y coinciden con el informe (tramos, piezas, terminales y totales)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import load_config, report, solve  # noqa: E402
from redaire.core.bim import (CIRCUIT_PSET, circuit_props, network_elements, number_text,  # noqa: E402
                              port_values)
from redaire.core.geom3d import plan  # noqa: E402
from redaire.core.io_json import load_network  # noqa: E402
from redaire.core.ports import encode, key_id, plan_ports  # noqa: E402

TIPOS = {"IfcReal": float, "IfcInteger": int}


def _red(circuito="UTA-01"):
    net = load_network(os.path.join(ROOT, "examples", "oficina.json"))
    net.settings.floor, net.settings.circuit_name = "Planta 1", circuito
    res = solve(net)
    return net, res, plan(net, res, load_config())


def _exportar(path, redes):
    """IFC como el que sale del exportador de FreeCAD (sin geometría), ya con ifc_post. redes: {nombre: (net, res, pl)}"""
    ifcopenshell = pytest.importorskip("ifcopenshell")
    import ifcopenshell.api
    from redaire.ifc_post import postprocess
    f = ifcopenshell.file(schema="IFC4")
    proj = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="P")
    ifcopenshell.api.run("unit.assign_unit", f)
    site = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcSite")
    bld = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcBuilding")
    ifcopenshell.api.run("aggregate.assign_object", f, relating_object=proj, products=[site])
    ifcopenshell.api.run("aggregate.assign_object", f, relating_object=site, products=[bld])
    circuitos = []
    for red, (net, res, pl) in redes.items():
        enc = encode(plan_ports(net, res, pl, net.settings, has_fan=False), red)
        flows = port_values(net, res, pl)
        circuitos.append({"circuito": net.settings.circuit_label, "red": red, "nombre": red, "pset": CIRCUIT_PSET,
                          "props": circuit_props(net, res, net.settings)})
        for el in network_elements(net, res, pl, net.settings):
            el.props["IdRedAire"] = ("IfcText", key_id(red, el.key))
            if el.key in enc:
                el.props.update({k: ("IfcText", v or "-") for k, v in enc[el.key].items()})
                el.props["PuertosCalculo"] = ("IfcText", flows.get(el.key, "-"))
            e = ifcopenshell.api.run("root.create_entity", f, ifc_class="Ifc" + el.ifc_type.replace(" ", ""), name=el.name)
            props = []
            for k, txt in el.ifc_properties().items():
                _, t, v = txt.split(";;")
                props.append(f.createIfcPropertySingleValue(k, None, f.create_entity(t, TIPOS.get(t, str)(v)), None))
            ps = f.createIfcPropertySet(ifcopenshell.guid.new(), None, "RedAire_Calculo", None, props)
            f.createIfcRelDefinesByProperties(ifcopenshell.guid.new(), None, None, None, [e], ps)
    f.write(path)
    postprocess(path, context={"circuitos": circuitos})
    return ifcopenshell.open(path)


def _psets(e):
    import ifcopenshell.util.element as ue
    return ue.get_psets(e)


def _igual(valor, texto):
    """El valor del IFC, redondeado como el informe, es la cifra del informe."""
    nd = len(texto.split(".")[1]) if "." in texto else 0
    return abs(float(valor) - float(texto)) <= 0.5 * 10 ** -nd + 0.0051


def test_tramos_y_terminales_como_en_el_informe(tmp_path):
    net, res, pl = _red()
    f = _exportar(str(tmp_path / "a.ifc"), {"Red": (net, res, pl)})
    tramos = {_psets(e)["RedAire_Calculo"]["Tramo"]: _psets(e)["RedAire_Calculo"] for e in f.by_type("IfcDuctSegment")}
    filas = {r[0]: dict(zip(report.SEG_HEAD, r)) for r in report.segment_rows(res)}
    assert tramos and set(tramos) <= set(filas)
    for sid, p in tramos.items():
        r = filas[sid]
        for prop, col in (("Caudal_m3h", "Q (m3/h)"), ("Longitud_m", "L (m)"), ("Velocidad_ms", "v (m/s)"),
                          ("Friccion_Pa_m", "R (Pa/m)"), ("DP_friccion_Pa", "ΔP fricción"),
                          ("DP_accesorios_Pa", "ΔP accesorios"), ("DP_tramo_Pa", "ΔP tramo"),
                          ("DP_acumulada_Pa", "ΔP acumulada")):
            assert _igual(p[prop], r[col]), (sid, prop, p[prop], r[col])
        assert (p["Nudo_inicio"], p["Nudo_fin"], p["Num_terminales"]) == (r["Desde"], r["Hasta"], r["Nº term."])
    terms = {_psets(e)["RedAire_Calculo"]["Terminal"]: _psets(e)["RedAire_Calculo"] for e in f.by_type("IfcAirTerminal")}
    for row in report.terminal_rows(res):
        r = dict(zip(report.TERM_HEAD, row))
        p = terms[r["Nombre"]]
        for prop, col in (("Caudal_m3h", "Q (m3/h)"), ("DP_terminal_Pa", "ΔP propio"), ("DP_total_Pa", "ΔP total"),
                          ("Exceso_a_regular_Pa", "Exceso a regular")):
            assert _igual(p[prop], r[col]), (r["Nombre"], prop, p[prop], r[col])
    # el camino crítico suma: sus tramos + el terminal = la ΔP crítica
    crit = [p for p in terms.values() if p["Camino_critico"] == "sí"]
    assert len(crit) == 1
    suma = sum(p["DP_tramo_Pa"] for p in tramos.values() if p["Camino_critico"] == "sí") + crit[0]["DP_terminal_Pa"]
    assert suma == pytest.approx(res.dp_critical, abs=0.1)


def test_piezas_como_en_el_informe(tmp_path):
    net, res, pl = _red()
    f = _exportar(str(tmp_path / "a.ifc"), {"Red": (net, res, pl)})
    en_ifc = set()
    for e in f.by_type("IfcDuctFitting"):
        p = _psets(e)["RedAire_Calculo"]
        for a in res.fittings.values():
            if a.node != p.get("Nudo"):
                continue
            if p["Elemento"] == "Derivación" and a.kind == "derivacion":
                j = next(j for j in range(1, 9) if f" → {a.seg_out} " in p.get(f"Camino{j}", ""))
                assert p[f"Camino{j}_DP_Pa"] == pytest.approx(a.dp, abs=0.006)
                assert p[f"Camino{j}_Caudal_m3h"] == pytest.approx(a.q_out, abs=0.06)
                en_ifc.add(a.id)
            elif p.get("Tramo_salida") == a.seg_out and a.kind != "derivacion":
                assert p["DP_Pa"] == pytest.approx(a.dp, abs=0.006)
                en_ifc.add(a.id)
    assert en_ifc == {a.id for a in res.fittings.values()}          # ninguna pieza calculada se queda fuera


def test_totales_en_el_sistema_y_en_cada_elemento(tmp_path):
    import ifcopenshell.validate
    net, res, pl = _red()
    f = _exportar(str(tmp_path / "a.ifc"), {"Red": (net, res, pl)})
    s = f.by_type("IfcDistributionSystem")[0]
    p = _psets(s)[CIRCUIT_PSET]
    resumen = dict((r[0], r[1]) for r in report.summary_rows(res))
    assert _igual(p["Caudal_total_m3h"], resumen["Caudal total (m3/h)"])
    assert _igual(p["DP_critico_Pa"], resumen["ΔP camino crítico (Pa)"])
    assert _igual(p["DP_requerida_Pa"], resumen["ΔP requerida ventilador (Pa)"])
    assert p["Terminal_critico"] == resumen["Terminal crítico"] and p["Estado_calculo"] == resumen["Estado"]
    assert p["DP_critico_Pa"] + p.get("DP_fija_equipo_Pa", 0) == pytest.approx(p["DP_requerida_Pa"], abs=0.02)
    assert p["Num_tramos"] == len(f.by_type("IfcDuctSegment"))
    for e in f.by_type("IfcElement"):
        assert _psets(e)[CIRCUIT_PSET]["Caudal_total_m3h"] == p["Caudal_total_m3h"]
    assert len([x for x in f.by_type("IfcPropertySet") if x.Name == CIRCUIT_PSET]) == 1        # compartido, no copiado
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f, log)
    assert not [m for m in log.statements if m.get("level") == "error"], log.statements[:3]


def test_datos_estandar_y_caudal_que_se_conserva_en_los_puertos(tmp_path):
    net, res, pl = _red()
    f = _exportar(str(tmp_path / "a.ifc"), {"Red": (net, res, pl)})
    q = {}
    for port in f.by_type("IfcDistributionPort"):
        ps = {x.Name: x for r in port.IsDefinedBy for x in r.RelatingPropertyDefinition.HasProperties}
        q[port.id()] = ps["VolumetricFlowRate"].SetPointValue.wrappedValue * 3600
    for r in f.by_type("IfcRelConnectsPorts"):                  # lo que sale de una boca entra en la siguiente
        assert q[r.RelatingPort.id()] == pytest.approx(q[r.RelatedPort.id()], abs=0.1)
    e = f.by_type("IfcDuctSegment")[0]
    assert _psets(e)["Pset_DuctSegmentTypeCommon"]["WorkingPressure"] == net.settings.pressure_class
    kinds = {u.UnitType for u in f.by_type("IfcUnitAssignment")[0].Units}
    assert {"PRESSUREUNIT", "VOLUMETRICFLOWRATEUNIT", "LINEARVELOCITYUNIT"} <= kinds
    assert not any("PuertosCalculo" in _psets(x).get("RedAire_Calculo", {}) for x in f.by_type("IfcElement"))


def test_dos_redes_con_el_mismo_circuito(tmp_path):
    a, b = _red(), _red()
    b[1].q_total = 999.0
    f = _exportar(str(tmp_path / "a.ifc"), {"Red": a, "Red001": b})
    assert len(f.by_type("IfcDistributionSystem")) == 1
    assert {f"{CIRCUIT_PSET} · Red", f"{CIRCUIT_PSET} · Red001"} <= set(_psets(f.by_type("IfcDistributionSystem")[0]))
    for e in f.by_type("IfcElement"):
        ps = _psets(e)
        red = ps["RedAire_Calculo"]["IdRedAire"].split(":")[0]
        assert [k for k in ps if k.startswith(CIRCUIT_PSET)] == [f"{CIRCUIT_PSET} · {red}"]


def test_pendiente_nunca_es_cero(tmp_path):
    net, res, pl = _red()
    res.dp_critical = res.fan_dp_required = res.critical_terminal = None
    f = _exportar(str(tmp_path / "a.ifc"), {"Red": (net, res, pl)})
    p = _psets(f.by_type("IfcDistributionSystem")[0])[CIRCUIT_PSET]
    assert p["DP_critico_Pa"] == p["DP_requerida_Pa"] == p["Terminal_critico"] == "PENDIENTE"


def test_numeros_con_todas_sus_cifras():
    """Antes iban con 4 cifras: 12 345 m³/h salía 12 340 y no coincidía con el informe."""
    assert number_text("Caudal_m3h", 12345.0) == "12345"
    assert number_text("Caudal_total_m3h", 123456.7) == "123456.7"
    assert number_text("DP_Pa", 3.0944321) == "3.09"
    assert number_text("DP_Pa", 0.0012) == "0.0012"              # pequeño, pero no cero
    assert number_text("DP_Pa", -0.456) == "-0.46"
    assert number_text("Velocidad_ms", 0.0) == "0"
    assert number_text("K", 100.0) == "100"
