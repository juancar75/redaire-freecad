# SPDX-License-Identifier: GPL-3.0-or-later
"""Usos al entrar en RedAire Conductos (core/usos.py): la lista, sus ambientes y las reglas de aire exterior."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from redaire.core import usos  # noqa: E402


def test_lista_de_usos_que_pidio_juancar():
    nombres = [u.nombre for u in usos.USOS]
    for n in ("Garaje", "Oficinas", "Gimnasio", "Colegio", "Viviendas"):
        assert n in nombres
    viv = next(u for u in usos.USOS if u.key == "viviendas")
    assert [k for k, _ in viv.ambientes] == ["ventilacion_viviendas", "clima_viviendas", "zonas_comunes"]
    assert usos.uso_de("asbuilt_garaje").key == "garaje"
    assert usos.uso_de("libre") is None


def test_cada_ambiente_de_la_lista_existe():
    """Ningún uso apunta a un ambiente que gui/ambientes.py no conozca (se lee el fichero: sin FreeCAD)."""
    src = open(os.path.join(os.path.dirname(__file__), "..", "redaire", "gui", "ambientes.py"), encoding="utf-8").read()
    for u in usos.USOS:
        for k, _ in u.ambientes:
            assert f'"{k}": (' in src, k


def test_aire_exterior_gimnasio_ida3_con_ocupacion_estimada():
    r = usos.aire_exterior("clima_gimnasio", 200.0)
    # 200 m² / 5 m²/persona (DB-SI, gimnasio con aparatos) = 40 personas × 8 l/s (IDA 3) = 320 l/s
    assert r["estimada"] and abs(r["personas"] - 40) < 1e-9 and abs(r["ls"] - 320) < 1e-9
    assert abs(r["m3h"] - 1152) < 1e-9 and "ESTIMADAS" in r["como"]


def test_aire_exterior_colegio_con_ocupacion_del_proyecto():
    r = usos.aire_exterior("clima_colegio", 60.0, personas=25)
    assert not r["estimada"] and abs(r["ls"] - 312.5) < 1e-9          # 25 × 12,5 (IDA 2)
    r = usos.aire_exterior("clima_colegio", 60.0)                      # aula: 1,5 m²/persona → 40 personas
    assert abs(r["personas"] - 40) < 1e-9 and abs(r["ls"] - 500) < 1e-9


def test_sin_reglas_rite_en_garaje_y_viviendas():
    assert usos.aire_exterior("garaje", 500) is None
    assert usos.reglas_texto("garaje") == []
    assert "HS 3" in usos.reglas_texto("clima_viviendas")[0]
    assert any("IDA 3" in t for t in usos.reglas_texto("clima_gimnasio"))
