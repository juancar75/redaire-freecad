# SPDX-License-Identifier: GPL-3.0-or-later
"""Pasa el conversor de DWG de RedAire a otra versión de acadrust (lo usa .github/workflows/acadrust.yml).

    python tools/redaire-dwg2dxf/actualizar_acadrust.py 0.7.0

Cambia la versión fija de acadrust (Cargo.toml y el texto de --version), sube la del conversor (1.0.0 → 1.0.1;
RedAire descarga entonces el nuevo solo, core/dwg.update_own) y la de RedAire (0.170.0 → 0.170.1, para que llegue
con «Buscar actualizaciones»), y anota el cambio en CHANGELOG.md. Escribe en la salida la versión nueva del
conversor. Sin cambios si ya está en esa versión.
"""
import datetime
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _rw(rel, fn):
    p = os.path.join(ROOT, rel)
    with open(p, encoding="utf-8") as fh:
        s = fh.read()
    new = fn(s)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new)
    return new


def _bump(v):
    a, b, c = (int(x) for x in v.split("."))
    return f"{a}.{b}.{c + 1}"


def current_acadrust():
    s = open(os.path.join(ROOT, "tools", "redaire-dwg2dxf", "Cargo.toml"), encoding="utf-8").read()
    return re.search(r'acadrust = \{ version = "=([^"]+)"', s).group(1)


def update(new: str, today: str = "") -> str:
    """Hace los cambios. Devuelve la versión nueva del conversor ("" si ya estaba en ``new``)."""
    old = current_acadrust()
    if old == new:
        return ""
    today = today or datetime.date.today().isoformat()
    conv = {}

    def cargo(s):
        conv["old"] = re.search(r'^version = "([^"]+)"', s, re.M).group(1)
        conv["new"] = _bump(conv["old"])
        s = re.sub(r'^version = "[^"]+"', f'version = "{conv["new"]}"', s, count=1, flags=re.M)
        return s.replace(f'acadrust = {{ version = "={old}"', f'acadrust = {{ version = "={new}"')
    _rw("tools/redaire-dwg2dxf/Cargo.toml", cargo)
    _rw("tools/redaire-dwg2dxf/src/main.rs", lambda s: s.replace(f"(acadrust {old})", f"(acadrust {new})"))
    _rw("redaire/core/dwg.py", lambda s: re.sub(r'^OWN_VERSION = "[^"]+"', f'OWN_VERSION = "{conv["new"]}"', s,
                                                count=1, flags=re.M))
    ver = {}

    def pkg(s):
        ver["old"] = re.search(r"<version>([^<]+)</version>", s).group(1)
        ver["new"] = _bump(ver["old"])
        return s.replace(f"<version>{ver['old']}</version>", f"<version>{ver['new']}</version>", 1)
    _rw("package.xml", pkg)
    _rw("redaire/__init__.py", lambda s: s.replace(f'__version__ = "{ver["old"]}"', f'__version__ = "{ver["new"]}"'))
    _rw("CHANGELOG.md", lambda s: s.replace(
        "# Cambios de RedIFC (RedAire y RedAgua)\n\n",
        f"# Cambios de RedIFC (RedAire y RedAgua)\n\n## {ver['new']} — {today}\n\n- **Conversor de DWG {conv['new']}** con acadrust "
        f"{new} (antes {old}). RedAire lo descarga solo la próxima vez que cargues un DWG.\n\n", 1))
    return conv["new"]


if __name__ == "__main__":
    print(update(sys.argv[1]))
