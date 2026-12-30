# SPDX-License-Identifier: GPL-3.0-or-later
"""Modo guiado (core/guide.py): orden de pasos y frases del trazado."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import guide  # noqa: E402
from redaire.core.route import Route  # noqa: E402


def test_next_step_follows_work_order():
    """Equipo → conducto → rejillas → calcular → revisar; los ramales son opcionales y no bloquean."""
    st = {"equipos": 0, "lineas": 0, "tes": 0, "terminales": 0, "calculada": False}
    assert guide.next_step(st).key == "equipo"
    st["equipos"] = 1
    assert guide.next_step(st).key == "conducto"
    st["lineas"] = 3
    assert guide.next_step(st).key == "terminales"
    st["terminales"] = 4
    assert guide.next_step(st).key == "calcular"
    st["calculada"] = True
    assert guide.next_step(st).key == "revisar"
    assert not guide.done_steps(st)["ramales"]
    st["tes"] = 1
    assert guide.done_steps(st)["ramales"]


def test_calculated_without_lines_is_not_done():
    st = {"equipos": 1, "lineas": 0, "calculada": True}
    assert not guide.done_steps(st)["calcular"]


def test_every_step_of_every_ambient_can_be_marked():
    """Un paso sin su entrada en done_steps rompía el panel Pasos (0.185.0, gimnasios), aunque fuera opcional."""
    done = guide.done_steps({})
    for amb in ("", "garaje", "asbuilt_garaje", "zonas_comunes", "clima_gimnasio", "clima_oficina", "ventilacion_viviendas"):
        assert [s.key for s in guide.steps_for(amb) if s.key not in done] == [], amb


def test_every_step_has_a_command():
    from redaire.gui import toolbars
    cmds = set(toolbars.all_commands())
    for s in guide.STEPS:
        assert s.command in cmds, s.command


def test_route_hint_changes_with_clicks_and_hover():
    assert "ORIGEN" in guide.route_hint("conducto", 0)
    assert "SIGUIENTE" in guide.route_hint("conducto", 1, "eje X") and "eje X" in guide.route_hint("conducto", 1, "eje X")
    assert "TERMINAR" in guide.route_hint("conducto", 3)
    assert "te" in guide.route_hint("conducto", 0, "en tramo")
    # ramal: el primer clic tiene que ir sobre un conducto
    h = guide.route_hint("ramal", 0, "libre")
    assert "SOBRE un conducto" in h and "aquí no hay ninguno" in h
    assert "aquí no hay" not in guide.route_hint("ramal", 0, "en tramo")
    assert guide.starts_branch("en tramo") and guide.starts_branch("extremo")
    assert not guide.starts_branch("libre") and not guide.starts_branch("eje X")


def test_after_route_message():
    st = {"equipos": 1, "lineas": 2, "terminales": 0, "calculada": True}
    assert "rejillas" in guide.after_route(st)
    st["terminales"] = 2
    assert "avisos" in guide.after_route(st)


def test_route_snaps_to_plain_fan_point():
    """Ventilador sin modelo (boca sin sentido): el primer clic cerca se engancha a su punto y su cota."""
    r = Route(2800, [], ports=[((1000, 1000, 3000), None)])
    s = r.propose((1080, 1010, 0), tol=50)
    assert s.kind == "boca" and s.point == (1000, 1000, 3000) and s.direction is None
    r.add(s)
    assert r.z == 3000
    s2 = r.propose((4000, 1020, 0), tol=50)                # luego, bloqueo de ejes normal
    assert s2.kind == "eje X" and s2.point == (4000, 1000, 3000)


def test_place_and_magnet_hints():
    """Colocar y conectar y rejillas con imán: la frase sigue al ratón y al color."""
    assert "Pincha en la planta" in guide.place_hint(0)
    assert "1.85 m" in guide.place_hint(0, 1850.0)
    assert "TERMINAR" in guide.place_hint(2)
    assert "dibuja antes el conducto" in guide.place_hint(0, None, has_ducts=False)
    assert "Acerca el ratón" in guide.magnet_hint(0)
    assert "VERDE" in guide.magnet_hint(0, "ok", "lateral izquierda")
    assert "ÁMBAR" in guide.magnet_hint(1, "aviso", "abajo", ["recto corto"]) and "recto corto" in guide.magnet_hint(
        1, "aviso", "abajo", ["recto corto"])
    rojo = guide.magnet_hint(1, "mal", "arriba", ["se solapa"])
    assert "ROJO" in rojo and "se solapa" in rojo and "gírala con R" in rojo
    assert "TERMINA" in guide.magnet_hint(3)


def test_chained_launches_next_only_when_the_step_gets_done():
    """Encadenar pasos: al quedar hecho el paso que tocaba, el siguiente; abrir o deshacer no lanza nada."""
    st = {"equipos": 0, "lineas": 0, "tes": 0, "terminales": 0, "calculada": False}
    assert guide.chained("", st) is None                     # documento recién abierto
    assert guide.chained("equipo", st) is None               # aún no está hecho
    st["equipos"] = 1
    assert guide.chained("equipo", st).key == "conducto"
    st.update(lineas=3, terminales=4, calculada=True)
    assert guide.chained("conducto", st).key == "revisar"    # salta lo ya hecho
    st["equipos"] = 0                                        # deshacer: el paso vuelve a estar sin hacer
    assert guide.chained("equipo", st) is None
