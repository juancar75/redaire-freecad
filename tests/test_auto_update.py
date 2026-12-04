# SPDX-License-Identifier: GPL-3.0-or-later
"""Flujo 'dibujo ruta, pongo rejillas, calcula' y actualizador."""
import os
import sys
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire import __version__, updater  # noqa: E402
from redaire.core import Network  # noqa: E402
from redaire.core.geom import snap_on_segment  # noqa: E402


def test_snap_on_segment():
    a, b = (0, 0, 0), (5000, 0, 0)
    assert snap_on_segment((150, 80, 0), a, b) == (0.0, 0.0, 0.0)          # cerca de extremo
    assert snap_on_segment((2500, 200, 0), a, b) == (2500.0, 0.0, 0.0)     # proyección
    assert snap_on_segment((9000, 0, 0), a, b) == (5000.0, 0.0, 0.0)


def test_split_points_and_free_ends():
    net = Network.from_lines([((0, 0, 0), (6000, 0, 0))], split_points=[(3000, 0, 0)])
    assert len(net.segments) == 2
    mid = net.find_node((3000, 0, 0)).id
    assert sorted(net.free_ends()) == sorted(n for n in net.nodes if n != mid)


def test_version_compare():
    assert updater.parse_version("v1.2") == (1, 2, 0)
    assert updater.is_newer("v0.10.0", "0.9.9")
    assert not updater.is_newer(__version__)


def test_package_xml_version_matches():
    with open(os.path.join(ROOT, "package.xml"), encoding="utf-8") as f:
        assert f"<version>{__version__}</version>" in f.read()


def _fake_release(tmp_path, with_initgui=True):
    z = tmp_path / "rel.zip"
    with zipfile.ZipFile(z, "w") as f:
        top = "juancar75-redaire-freecad-abc123/"
        if with_initgui:
            f.writestr(top + "InitGui.py", "# nueva\n")
        f.writestr(top + "redaire/__init__.py", '__version__ = "9.9.9"\n')
    return str(z)


def test_install_from_zip(tmp_path):
    dest = tmp_path / "Mod" / "RedAire"
    (dest / "redaire").mkdir(parents=True)
    (dest / "InitGui.py").write_text("# vieja\n")
    (dest / "obsoleto.py").write_text("x")
    backup = updater.install_from_zip(_fake_release(tmp_path), str(dest), str(tmp_path / "copias"))
    assert (dest / "InitGui.py").read_text() == "# nueva\n"
    assert "9.9.9" in (dest / "redaire" / "__init__.py").read_text()
    assert not (dest / "obsoleto.py").exists()
    assert os.path.isfile(backup)


def test_install_rejects_bad_zip_and_git(tmp_path):
    dest = tmp_path / "RedAire"
    dest.mkdir()
    (dest / "InitGui.py").write_text("# vieja\n")
    with pytest.raises(updater.UpdateError):
        updater.install_from_zip(_fake_release(tmp_path, with_initgui=False), str(dest), str(tmp_path / "c"))
    assert (dest / "InitGui.py").read_text() == "# vieja\n"
    (dest / ".git").mkdir()
    with pytest.raises(updater.UpdateError, match="git"):
        updater.install_from_zip(_fake_release(tmp_path), str(dest), str(tmp_path / "c"))


def test_changelog_section():
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        notes = updater.changelog_section(f.read(), __version__)
    assert notes and "0.1.0" not in notes


def test_installer_install_and_backup(tmp_path):
    sys.path.insert(0, os.path.join(ROOT, "installer"))
    import instalar_redaire as inst
    user = tmp_path / "FreeCAD"
    (user / "v1-1").mkdir(parents=True)
    assert inst.freecad_user_dirs(appdata=str(tmp_path)) == [str(user / "v1-1")]
    dest, backup = inst.install(ROOT, str(user / "v1-1"))
    assert os.path.isfile(os.path.join(dest, "InitGui.py"))
    assert not os.path.exists(os.path.join(dest, "tests"))
    assert backup is None
    dest, backup = inst.install(ROOT, str(user / "v1-1"))
    assert backup and os.path.isfile(backup)
    assert inst.payload_version(dest) == __version__
    assert inst.uninstall(str(user / "v1-1")) and not os.path.exists(dest)


def test_errores_de_token(monkeypatch):
    import io
    import urllib.error

    def fake(code):
        def _open(req, timeout=0):
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(b""))
        return _open
    monkeypatch.setattr(updater.urllib.request, "urlopen", fake(401))
    with pytest.raises(updater.UpdateError, match="^token: GitHub rechaza el token"):
        updater.latest_release("malo")
    monkeypatch.setattr(updater.urllib.request, "urlopen", fake(404))
    with pytest.raises(updater.UpdateError, match="no tiene acceso a redaire-freecad"):
        updater.latest_release("sin-permiso")
    with pytest.raises(updater.UpdateError, match="falta el token"):
        updater.latest_release(None)


def test_find_latest_prueba_primero_sin_token(monkeypatch):
    """Repositorio público: basta sin token aunque haya uno guardado (caducado o no)."""
    vistos = []

    def fake_latest(token=None):
        vistos.append(token)
        return {"version": "9.9.9"}
    monkeypatch.setattr(updater, "latest_release", fake_latest)
    rel, usado = updater.find_latest("viejo")
    assert rel["version"] == "9.9.9" and usado is None and vistos == [None]


def test_find_latest_usa_el_token_si_es_privado(monkeypatch):
    """Repositorio privado: sin token falla y entonces se usa el guardado."""
    def fake_latest(token=None):
        if not token:
            raise updater.UpdateError("token: el repositorio es privado y falta el token.")
        return {"version": "9.9.9"}
    monkeypatch.setattr(updater, "latest_release", fake_latest)
    assert updater.find_latest("bueno") == ({"version": "9.9.9"}, "bueno")
    with pytest.raises(updater.UpdateError, match="falta el token"):
        updater.find_latest(None)
