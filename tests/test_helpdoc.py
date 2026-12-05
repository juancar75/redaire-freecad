# SPDX-License-Identifier: GPL-3.0-or-later
"""Fichas «?» de las herramientas (core/helpdoc.py)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redaire.core import guide, helpdoc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
h = helpdoc

MD = """# Hoja

## Garaje
**Barrido del aire (CFD)** (barra Garaje): todo sin salir de RedAire.

Otro párrafo que nombra barrido del aire (cfd) sin negrita.

**Detectores de CO**: otra cosa.
"""


def test_ficha_completa():
    md = helpdoc.card("RedAire_GarageCFD", "Barrido del aire (CFD)", "Simulación del aire.", "Garaje: barrido.",
                      "", ["RedAire · Garaje"], MD, guide.STEPS_GARAJE)
    for part in ("## Barrido del aire (CFD)", "### Qué hace", "### Cómo se usa (panel Pasos)",
                 "Barra «Garaje»", "### Normativa y criterios", "Libro Blanco", "Criterio RedAire",
                 "### En la hoja de ayuda", "todo sin salir de RedAire"):
        assert part in md, part
    assert "Otro párrafo" not in md                        # con negrita, solo los párrafos en negrita


def test_normativa_del_garaje_sale_del_codigo():
    src, crit = helpdoc.norms("RedAire_GarageCO")
    assert any("OCAS" in s for s in src) and any("UNE 100166" in s for s in src) and crit
    src, _ = helpdoc.norms("RedAire_GarageCheck")
    assert any("HS 3" in s for s in src) and any("SI 3" in s for s in src)
    assert any("GTREBT" in s for s in helpdoc.norms("RedAire_GarageDistribute")[0])
    assert helpdoc.norms("RedAire_Nada") == ([], [])


def test_buscar_y_resolver_boton():
    cmds = {"RedAire_GarageCO": ("Detectores de CO", "Detección de CO y NO₂"),
            "RedAire_Route": ("Dibujar conducto", "Pincha puntos")}
    assert helpdoc.find(cmds, "deteccion no₂") == ["RedAire_GarageCO"]
    assert helpdoc.find(cmds, "") == list(cmds)
    assert helpdoc.resolve("RedAire_Route", "", cmds) == "RedAire_Route"
    assert helpdoc.resolve("", "&Detectores de CO", cmds) == "RedAire_GarageCO"
    assert helpdoc.resolve("Std_New", "Nuevo", cmds) is None


def test_toda_herramienta_tiene_su_parrafo_en_la_hoja():
    """La «?» siempre al día: cada botón de RedAire tiene su párrafo en la hoja de ayuda o en el manual."""
    sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))
    from redaire.gui import commands
    md = open(os.path.join(ROOT, "HOJA_AYUDA.md"), encoding="utf-8").read() + "\n\n" + \
        open(os.path.join(ROOT, "HELP.md"), encoding="utf-8").read()
    falta = [c.MENU for c in commands.COMMANDS.values() if getattr(c, "MENU", "") and
             not h.sheet_paragraphs(md, c.MENU)]
    assert not falta, falta


def test_temas_y_novedades():
    md = open(os.path.join(ROOT, "HOJA_AYUDA.md"), encoding="utf-8").read()
    heads = [t for t, _b in h.topics(md)]
    assert "Deshacer y rehacer" in heads and any(t.startswith("Bloquear ancho o alto") for t in heads)
    assert "Deshacer y rehacer" in h.find_topics(md, "ctrl+z")
    log = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
    from redaire import __version__
    assert f"### {__version__}" in h.news(log)
