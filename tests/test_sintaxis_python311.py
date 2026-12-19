"""FreeCAD 1.0 trae Python 3.11: todo el código debe compilar con 3.11.

La 0.177.0 se publicó con una f-string anidada con las mismas comillas
(válida desde 3.12) y rompió la CI. Esta prueba lo detecta en local cuando
hay un python3.11 en el PATH; si no lo hay, lo comprueba la CI (que usa 3.11).
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_compila_con_python_311():
    if sys.version_info[:2] == (3, 11):
        exe = sys.executable
    else:
        exe = shutil.which("python3.11")
    if not exe:
        pytest.skip("no hay python3.11 en el PATH")
    dirs = [str(ROOT / d) for d in ("redaire", "installer", "tests", "tools")
            if (ROOT / d).is_dir()]
    r = subprocess.run([exe, "-c", (
        "import ast, pathlib, sys\n"
        "bad = []\n"
        "for d in sys.argv[1:]:\n"
        "    for p in pathlib.Path(d).rglob('*.py'):\n"
        "        try: ast.parse(p.read_text(encoding='utf-8'), str(p))\n"
        "        except SyntaxError as e: bad.append(f'{p}:{e.lineno}: {e.msg}')\n"
        "print('\\n'.join(bad)); sys.exit(1 if bad else 0)\n")] + dirs,
        capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
