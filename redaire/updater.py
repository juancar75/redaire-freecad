# SPDX-License-Identifier: GPL-3.0-or-later
"""Comprobación e instalación de nuevas versiones desde GitHub (sin FreeCAD).

Versión publicada = la de ``package.xml`` en la rama ``main`` de GitHub. Publicar
una versión es subir el número en ``package.xml`` y ``redaire/__init__.py``, anotar
los cambios en ``CHANGELOG.md`` y hacer push a ``main``.
Se consulta primero sin token (repositorio público: un clic, sin preguntas). Solo si
GitHub lo niega (repositorio privado) hace falta un token de solo lectura
(fine-grained, permiso *Contents: Read-only* sobre este repositorio).
"""
from __future__ import annotations

import os
import re
import shutil
import tempfile
import urllib.error
import urllib.request
import zipfile
from typing import Optional, Tuple

from . import CONJUNTO, __version__

REPO = "juancar75/redifc"     # antes redaire-freecad: GitHub reenvía desde ese nombre (301); no crear otro repositorio con él
REPO_NAME = REPO.split("/")[1]
API = f"https://api.github.com/repos/{REPO}"
TIMEOUT = 15


class UpdateError(Exception):
    """Error de actualización con mensaje para el usuario."""
    pass


def parse_version(v: str) -> Tuple[int, ...]:
    """'v1.2.3' -> (1, 2, 3); lo que falte cuenta como 0."""
    v = (v or "").strip().lstrip("vV")
    out = []
    for part in v.split("."):
        num = "".join(ch for ch in part if ch.isdigit())
        out.append(int(num) if num else 0)
    while len(out) < 3:
        out.append(0)
    return tuple(out)


def is_newer(remote: str, local: str = __version__) -> bool:
    """True si remote es posterior a local."""
    return parse_version(remote) > parse_version(local)


def _request(url: str, token: Optional[str] = None, accept: str = "application/vnd.github+json"):
    """GET a GitHub con token opcional; traduce los errores HTTP a UpdateError legibles."""
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "RedAire-FreeCAD"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        return urllib.request.urlopen(req, timeout=TIMEOUT)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise UpdateError("token: GitHub rechaza el token (caducado, revocado o mal copiado). "
                              "Crea uno nuevo y pégalo.") from e
        if e.code == 403 and e.headers.get("X-RateLimit-Remaining") == "0":
            raise UpdateError("GitHub limita las consultas sin token: espera una hora o pon un token.") from e
        if e.code in (403, 404):
            raise UpdateError("token: el repositorio es privado y " +
                              ("falta el token." if not token else
                               f"el token no tiene acceso a {REPO_NAME} (al crearlo, en Repository "
                               f"access elige {REPO_NAME} y en Permissions → Contents: Read-only).")) from e
        raise UpdateError(f"GitHub respondió {e.code}") from e
    except urllib.error.URLError as e:
        raise UpdateError(f"Sin conexión con GitHub: {e.reason}") from e


BRANCH = "main"


def _raw(path: str, token: Optional[str]) -> str:
    """Contenido de un fichero del repositorio en la rama main."""
    with _request(f"{API}/contents/{path}?ref={BRANCH}", token, accept="application/vnd.github.raw") as r:
        return r.read().decode("utf-8")


def changelog_section(text: str, version: str) -> str:
    """Notas de CHANGELOG.md desde la cabecera de ``version`` hasta la siguiente."""
    m = re.search(rf"^##\s*\[?v?{re.escape(version)}\]?.*?$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else ""


def latest_release(token: Optional[str] = None) -> dict:
    """{'version', 'name', 'notes', 'zip_url', 'url'} de la versión publicada en main."""
    xml = _raw("package.xml", token)
    m = re.search(r"<version>\s*([^<\s]+)\s*</version>", xml)
    if not m:
        raise UpdateError("package.xml de GitHub sin <version>")
    version = m.group(1)
    try:
        notes = changelog_section(_raw("CHANGELOG.md", token), version)
    except UpdateError:
        notes = ""
    return {"version": version, "name": f"{CONJUNTO} {version}", "notes": notes,
            "zip_url": f"{API}/zipball/{BRANCH}", "url": f"https://github.com/{REPO}"}


def find_latest(token: Optional[str] = None) -> Tuple[dict, Optional[str]]:
    """Versión publicada probando primero SIN token y, si GitHub lo niega, con ``token``.

    Devuelve ``(release, token_usado)`` (``token_usado`` es None si bastó sin token), para
    descargar después de la misma forma. Así, con el repositorio público no se usa ni se
    pide token nunca, y un token caducado guardado no estorba."""
    try:
        return latest_release(None), None
    except UpdateError as e:
        if not token or not str(e).startswith("token:"):
            raise
    return latest_release(token), token


def install_root() -> str:
    """Carpeta del banco de trabajo (la que contiene InitGui.py)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def download(zip_url: str, token: Optional[str] = None) -> str:
    """Descarga el zip de la versión a un fichero temporal y devuelve su ruta."""
    fd, path = tempfile.mkstemp(suffix=".zip", prefix="redaire_")
    with os.fdopen(fd, "wb") as f, _request(zip_url, token, accept="application/vnd.github+json") as r:
        shutil.copyfileobj(r, f)
    return path


def install_from_zip(zip_path: str, dest: Optional[str] = None, backup_dir: Optional[str] = None) -> str:
    """Sustituye la instalación por el contenido del zip. Devuelve la ruta de la copia de seguridad."""
    dest = os.path.abspath(dest or install_root())
    if os.path.exists(os.path.join(dest, ".git")):
        raise UpdateError("Esta instalación es un clon de git: actualiza con 'git pull' (o GitHub Desktop).")
    tmp = tempfile.mkdtemp(prefix="redaire_upd_")
    try:
        with zipfile.ZipFile(zip_path) as z:
            for m in z.namelist():  # no escribir fuera de tmp
                target = os.path.abspath(os.path.join(tmp, m))
                if not target.startswith(os.path.abspath(tmp) + os.sep):
                    raise UpdateError(f"Ruta no válida en el zip: {m}")
            z.extractall(tmp)
        tops = [os.path.join(tmp, n) for n in os.listdir(tmp)]
        src = tops[0] if len(tops) == 1 and os.path.isdir(tops[0]) else tmp
        if not (os.path.isfile(os.path.join(src, "InitGui.py")) and os.path.isdir(os.path.join(src, "redaire"))):
            raise UpdateError("El paquete descargado no es RedIFC (falta InitGui.py)")

        backup_dir = backup_dir or os.path.join(tempfile.gettempdir(), "RedAire_copias")
        os.makedirs(backup_dir, exist_ok=True)
        backup = shutil.make_archive(os.path.join(backup_dir, f"RedAire_{__version__}"), "zip", dest)

        keep = set(os.listdir(src))
        for name in os.listdir(dest):  # espejo: quitar lo que ya no existe en la nueva versión
            if name not in keep:
                p = os.path.join(dest, name)
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        shutil.copytree(src, dest, dirs_exist_ok=True)
        return backup
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
