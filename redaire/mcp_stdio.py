# SPDX-License-Identifier: GPL-3.0-or-later
"""Servidor MCP de RedAire para Claude Desktop y Claude Code (stdio, solo biblioteca estándar).

Claude Desktop lo arranca con el Python de FreeCAD (lo configura el botón «Asistente Claude» →
«Conectar con Claude Desktop»). Este proceso no abre FreeCAD: reenvía cada llamada a la herramienta al
FreeCAD que está abierto, por un puerto local (127.0.0.1) con una clave que FreeCAD apunta en
``~/.redaire/mcp.json`` al activar la conexión. Así Claude trabaja sobre el documento que el técnico tiene
delante y FreeCAD pide permiso antes de cambiar nada.

Uso a mano: ``python redaire/mcp_stdio.py`` (lee JSON-RPC por la entrada estándar, una línea por mensaje).
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))           # para «import redaire» sin instalar nada

from redaire import __version__  # noqa: E402
from redaire.core import assistant  # noqa: E402

BRIDGE_FILE = os.path.join(os.path.expanduser("~"), ".redaire", "mcp.json")
NOT_OPEN = ("FreeCAD con RedAire no está escuchando. Abre FreeCAD, pulsa «Asistente Claude» y activa "
            "«Conectar con Claude Desktop».")


def bridge_call(name: str, args: dict, path: str = BRIDGE_FILE, timeout: float = 600.0) -> str:
    """Pide a FreeCAD que ejecute la herramienta. El permiso del técnico puede tardar: timeout largo."""
    try:
        with open(path, encoding="utf-8") as f:
            info = json.load(f)
    except (OSError, ValueError):
        raise RuntimeError(NOT_OPEN)
    body = json.dumps({"name": name, "arguments": args}).encode("utf-8")
    req = urllib.request.Request(f"http://127.0.0.1:{int(info['port'])}/tool", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + str(info["token"])})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # local: nunca por un proxy
    try:
        with opener.open(req, timeout=timeout) as r:
            out = json.loads(r.read().decode("utf-8"))
    except urllib.error.URLError:
        raise RuntimeError(NOT_OPEN)
    if out.get("error"):
        raise RuntimeError(out["error"])
    return out.get("text", "")


def main(stdin=sys.stdin, stdout=sys.stdout) -> None:
    """Bucle stdio: una línea JSON-RPC por mensaje, respuesta en otra línea."""
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON no válido"}}
        else:
            resp = assistant.mcp_handle(msg, bridge_call, __version__)
        if resp is not None:
            stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            stdout.flush()


if __name__ == "__main__":
    # Windows: la consola puede no ser UTF-8; MCP exige UTF-8
    for s in (sys.stdin, sys.stdout):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    main()
