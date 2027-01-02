# SPDX-License-Identifier: GPL-3.0-or-later
"""Motor hidráulico EPANET 2.2 (EPA de Estados Unidos, licencia MIT), llamado por ``ctypes``. Sin FreeCAD.

Las bibliotecas están en ``redagua/terceros/epanet`` (Windows y Linux de 64 bits), con su licencia. Solo se usa el régimen permanente:
se abre un .inp y se cambian los emisores, que son las BIE abiertas.
"""
from __future__ import annotations

import ctypes as ct
import os
import sys
import tempfile

CARPETA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "terceros", "epanet")
EMISOR, ALTURA, PRESION = 3, 10, 11          # constantes EN_EMITTER, EN_HEAD y EN_PRESSURE
CAUDAL = 8                                   # EN_FLOW


def _libreria():
    if sys.platform.startswith("win"):
        ruta, carga = os.path.join(CARPETA, "epanet22.dll"), getattr(ct, "WinDLL", None)
    elif sys.platform.startswith("linux"):
        ruta, carga = os.path.join(CARPETA, "libepanet22.so"), ct.CDLL
    else:
        raise RuntimeError("El cálculo con EPANET solo está para Windows y Linux de 64 bits.")
    try:
        return carga(ruta)
    except OSError as e:
        raise RuntimeError(f"No se puede cargar EPANET ({os.path.basename(ruta)}): {e}") from e


class Epanet:
    """Una red abierta. Se usa con ``with``: al salir se cierra y se borran sus archivos."""

    def __init__(self, inp: str):
        self.lib = _libreria()
        self.lib.EN_setnodevalue.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_double]
        self.ph = ct.c_void_p()
        self._dir = tempfile.TemporaryDirectory()
        self._idx = {}
        antes = os.getcwd()
        os.chdir(self._dir.name)                 # así la ruta que ve EPANET no lleva tildes ni espacios
        try:
            with open("red.inp", "w", encoding="latin-1", errors="replace") as f:
                f.write(inp)
            self._ok(self.lib.EN_createproject(ct.byref(self.ph)))
            self._ok(self.lib.EN_open(self.ph, b"red.inp", b"red.rpt", b"red.out"))
            self._ok(self.lib.EN_openH(self.ph))
        except RuntimeError as e:
            self.lib.EN_close(self.ph)
            txt = str(e)
            if os.path.exists("red.rpt"):
                with open("red.rpt", encoding="latin-1") as f:
                    txt += "\n" + f.read()
            os.chdir(antes)
            self.cerrar()
            raise RuntimeError(txt) from e
        finally:
            os.chdir(antes)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.cerrar()

    def _ok(self, cod: int) -> int:
        if cod > 100:                            # hasta 100 son avisos
            txt = ct.create_string_buffer(256)
            self.lib.EN_geterror(cod, txt, 255)
            raise RuntimeError(f"EPANET: {txt.value.decode('latin-1')}")
        return cod

    def _i(self, clase: str, nombre: str) -> int:
        k = (clase, nombre)
        if k not in self._idx:
            n = ct.c_int()
            f = self.lib.EN_getnodeindex if clase == "nudo" else self.lib.EN_getlinkindex
            self._ok(f(self.ph, nombre.encode("latin-1"), ct.byref(n)))
            self._idx[k] = n.value
        return self._idx[k]

    def emisor(self, nudo: str, coef: float) -> None:
        """Abre (o cierra, con 0) una BIE."""
        self._ok(self.lib.EN_setnodevalue(self.ph, self._i("nudo", nudo), EMISOR, coef))

    def calcular(self) -> int:
        """Calcula y devuelve el aviso de EPANET (0: ninguno)."""
        t = ct.c_long()
        self._ok(self.lib.EN_initH(self.ph, 10))
        return self._ok(self.lib.EN_runH(self.ph, ct.byref(t)))

    def nudo(self, nombre: str, que: int = PRESION) -> float:
        """Presión (m.c.a.) o altura de un nudo."""
        v = ct.c_double()
        self._ok(self.lib.EN_getnodevalue(self.ph, self._i("nudo", nombre), que, ct.byref(v)))
        return v.value

    def tramo(self, nombre: str, que: int = CAUDAL) -> float:
        """Caudal de un tramo (l/s, con su signo)."""
        v = ct.c_double()
        self._ok(self.lib.EN_getlinkvalue(self.ph, self._i("tramo", nombre), que, ct.byref(v)))
        return v.value

    def cerrar(self) -> None:
        """Libera la red y borra sus archivos."""
        if self.ph:
            self.lib.EN_closeH(self.ph)
            self.lib.EN_close(self.ph)
            self.lib.EN_deleteproject(self.ph)
            self.ph = None
        try:
            self._dir.cleanup()
        except OSError:                          # Windows puede tardar en soltarlos
            pass
