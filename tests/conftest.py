# SPDX-License-Identifier: GPL-3.0-or-later
"""Configuración de pytest.

PySide6 a veces aborta al cerrar el intérprete en Linux sin pantalla ("none_dealloc" durante
la recolección de basura final), después de pasar todas las pruebas. Para que la CI refleje
el resultado real, al terminar la sesión se sale directamente con el código de pytest.
"""
import pytest
import os
import sys
import tempfile

# biblioteca propia de rejillas y ventiladores: una carpeta nueva en cada ejecución (no la del usuario)
os.environ["REDAIRE_BIBLIOTECA"] = tempfile.mkdtemp(prefix="redaire_biblioteca_")


def pytest_unconfigure(config):
    """Sale sin la limpieza final de Qt si se llegó a cargar PySide6."""
    if "PySide6" in sys.modules:
        try:                                   # Windows: cerrar ventanas antes de salir evita
            from PySide6 import QtCore, QtWidgets   # un "access violation" al descargar Qt
            app = QtWidgets.QApplication.instance()
            if app is not None:
                for w in app.topLevelWidgets():
                    w.close()
                    w.deleteLater()
                app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
                app.processEvents()
        except Exception:
            pass
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(getattr(config, "_redaire_status", 0))


def pytest_sessionfinish(session, exitstatus):
    """Guarda el código de salida para pytest_unconfigure."""
    session.config._redaire_status = int(exitstatus)


@pytest.fixture(autouse=True)
def _conversor_dwg_aislado(tmp_path_factory, monkeypatch):
    """Las pruebas no ven (ni descargan) el conversor de DWG de RedAire del equipo: su carpeta es temporal."""
    from redaire.core import dwg
    d = str(tmp_path_factory.mktemp("datos_redaire"))
    monkeypatch.setattr(dwg, "data_dir", lambda: d)
