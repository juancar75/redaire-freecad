# SPDX-License-Identifier: GPL-3.0-or-later
"""OpenFOAM para el CFD sin salir de RedAire (gui/foam.py): búsqueda, comando y descarga."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))

from redaire.gui import foam  # noqa: E402


def _install(root, version="v2212", mingw=False):
    if mingw:
        rc = root / "msys64" / "home" / "ofuser" / "OpenFOAM" / f"OpenFOAM-{version}" / "etc" / "bashrc"
        (root / "msys64" / "usr" / "bin").mkdir(parents=True)
        (root / "msys64" / "usr" / "bin" / "bash.exe").write_text("")
    else:
        rc = root / "etc" / "bashrc"
    rc.parent.mkdir(parents=True)
    rc.write_text(f"export WM_PROJECT=OpenFOAM\nexport WM_PROJECT_VERSION={version}\n")
    return rc


def test_esi_o_foundation(tmp_path):
    assert not foam.is_foundation(str(_install(tmp_path / "esi", "v2412")))
    assert foam.is_foundation(str(_install(tmp_path / "org", "12")))


def test_busca_la_carpeta_guardada_y_da_el_comando(tmp_path, monkeypatch):
    rc = _install(tmp_path / "of")
    monkeypatch.setattr(foam, "saved_dir", lambda: str(tmp_path / "of"))
    monkeypatch.setattr(foam.platform, "system", lambda: "Linux")
    f = foam.find()
    assert f.kind == "bashrc" and f.bashrc == str(rc) and not f.foundation
    cmd, env = foam.command(f, "/casos/s1")
    assert cmd[:2] == ["bash", "-c"] and str(rc) in cmd[2] and 'cd "/casos/s1" && sh Allrun' in cmd[2]


def test_windows_mingw(tmp_path, monkeypatch):
    root = tmp_path / "v2212"
    _install(root, mingw=True)
    monkeypatch.setattr(foam.platform, "system", lambda: "Windows")
    monkeypatch.setattr(foam, "saved_dir", lambda: str(root))
    f = foam.find()
    assert f.kind == "mingw" and "v2212" in f.label
    monkeypatch.setattr(foam, "_msys_path", lambda p: "/c/obras/caso")
    cmd, env = foam.command(f, r"C:\obras\caso")
    assert cmd[0].endswith("bash.exe") and "--login" in cmd
    assert "source $HOME/OpenFOAM/OpenFOAM-v2212/etc/bashrc" in cmd[-1] and 'cd "/c/obras/caso"' in cmd[-1]
    assert env["HOME"] == "/home/ofuser" and env["MSYSTEM"] == "MSYS"
    assert foam.can_install()
    assert foam.status_lines(None)[1].startswith("RedAire puede descargar")


def test_descarga_con_avance(tmp_path):
    src = tmp_path / "instalador.exe"
    src.write_bytes(b"x" * 200000)
    d = foam.Download(src.as_uri(), str(tmp_path / "of.exe")).start()
    d.thread.join(10)
    assert d.finished and not d.error and os.path.getsize(tmp_path / "of.exe") == 200000
    assert "MB" in d.text()
    bad = foam.Download((tmp_path / "no.exe").as_uri(), str(tmp_path / "x.exe")).start()
    bad.thread.join(10)
    assert bad.error.startswith("No se pudo descargar")
