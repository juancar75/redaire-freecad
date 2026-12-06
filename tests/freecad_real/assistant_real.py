# SPDX-License-Identifier: GPL-3.0-or-later
"""Asistente Claude con la interfaz REAL de FreeCAD (sin pantalla: xvfb-run o QT_QPA_PLATFORM=offscreen).

    xvfb-run -a freecad tests/freecad_real/assistant_real.py

Comprueba, sobre el ejemplo de la oficina: el botón abre el panel; las herramientas leen el modelo; el puente
MCP responde a ``redaire/mcp_stdio.py`` lanzado con el Python de FreeCAD (como lo lanza Claude Desktop) y
pide permiso para recalcular; la biblioteca «anthropic» se instala desde el panel con el pip de FreeCAD; y una
conversación completa (con un servidor local que hace de API de Claude) pasa por el panel. Resultado en
assistant_real_result.txt. No usa internet salvo para instalar «anthropic» de PyPI.
"""
import json
import os
import subprocess
import sys
import threading
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
OUTF = os.path.join(ROOT, "assistant_real_result.txt")
LOG, FAIL = [], []


def pump(ms):
    from PySide import QtWidgets
    t0 = time.time()
    while (time.time() - t0) * 1000 < ms:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def check(cond, what):
    (LOG if cond else FAIL).append(("OK " if cond else "") + what)


def fake_api():
    """Servidor local con la forma de la API de Mensajes: pide estado_proyecto y luego contesta."""
    from http.server import BaseHTTPRequestHandler, HTTPServer
    replies = [
        {"id": "m1", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "stop_reason": "tool_use",
         "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
         "content": [{"type": "thinking", "thinking": "", "signature": "s"},
                     {"type": "tool_use", "id": "tu1", "name": "estado_proyecto", "input": {}}]},
        {"id": "m2", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "stop_reason": "end_turn",
         "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
         "content": [{"type": "text", "text": "La oficina está calculada: te queda el informe."}]}]
    seen = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            out = json.dumps(replies.pop(0)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, seen


def run():
    import FreeCAD as App
    import FreeCADGui as Gui
    from PySide import QtWidgets
    exec(open(os.path.join(ROOT, "InitGui.py"), encoding="utf-8").read(), {"__name__": "InitGui"})
    Gui.activateWorkbench("RedAireWorkbench")
    pump(200)
    from redaire.gui import assistant
    from redaire.gui.demo import build_demo
    doc = build_demo()
    pump(100)

    # 1) botón y panel
    Gui.runCommand("RedAire_Assistant")
    pump(200)
    docks = [d for d in Gui.getMainWindow().findChildren(QtWidgets.QDockWidget)
             if d.objectName() == "RedAireAsistenteClaude"]
    check(len(docks) == 1 and docks[0].isVisible(), "el botón abre el panel «RedAire · Asistente Claude»")
    check(any("Asistente Claude" in (tb.windowTitle() + " ".join(a.text() for a in tb.actions()))
              for tb in Gui.getMainWindow().findChildren(QtWidgets.QToolBar)), "botón en la barra Perfil")

    # 2) herramientas sobre el modelo
    est = assistant.RUN["estado_proyecto"]({})
    check("2450" in est and "Pasos" in est, "estado_proyecto lee redes y pasos")
    check("### Tramos" in assistant.RUN["resultados_red"]({}), "resultados_red da las tablas")
    check("Calcular red" in assistant.RUN["listar_botones"]({}), "listar_botones")

    # 3) puente MCP con mcp_stdio.py lanzado por el Python de FreeCAD, como Claude Desktop
    assistant.BRIDGE_FILE = os.path.join(os.path.expanduser("~"), ".redaire", "mcp.json")
    assistant.start_bridge()
    py = assistant.freecad_python()
    LOG.append(f"Python de FreeCAD: {py}")
    asked = []
    assistant.ask_permission = lambda n, a: asked.append(n) or True
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "estado_proyecto", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "calcular", "arguments": {}}}]
    env = dict(os.environ, NO_PROXY="127.0.0.1,localhost")
    p = subprocess.Popen([py, assistant.SCRIPT], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    box = {}
    th = threading.Thread(target=lambda: box.update(out=p.communicate("\n".join(json.dumps(m) for m in msgs) + "\n",
                                                                      timeout=120)), daemon=True)
    th.start()
    t0 = time.time()
    while th.is_alive() and time.time() - t0 < 130:
        pump(50)                                  # el temporizador del panel ejecuta las herramientas
    out, err = box.get("out", ("", "sin respuesta"))
    resp = {r["id"]: r for r in (json.loads(x) for x in out.splitlines() if x.strip())}
    check(resp.get(1, {}).get("result", {}).get("serverInfo", {}).get("name") == "redaire",
          "MCP initialize" + ("" if 1 in resp else f" (stderr: {err[-400:]})"))
    check(len(resp.get(2, {}).get("result", {}).get("tools", [])) == 7, "MCP tools/list (7 herramientas)")
    t3 = resp.get(3, {}).get("result", {})
    check(not t3.get("isError") and "2450" in t3.get("content", [{}])[0].get("text", ""),
          "MCP estado_proyecto sobre el documento abierto")
    t4 = resp.get(4, {}).get("result", {})
    check(asked == ["calcular"] and not t4.get("isError"), "MCP calcular pide permiso en FreeCAD y calcula")
    assistant.stop_bridge()
    check(not os.path.exists(assistant.BRIDGE_FILE), "al desconectar se borra ~/.redaire/mcp.json")

    # 4) instalar «anthropic» desde el panel con el pip de FreeCAD
    QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes)
    QtWidgets.QMessageBox.warning = staticmethod(lambda *a, **k: FAIL.append("aviso: " + str(a[2])[:800]))
    sdk = assistant.load_sdk()
    if sdk is None and assistant.install_sdk(None):
        sdk = assistant.load_sdk()
    check(sdk is not None, f"biblioteca anthropic en FreeCAD ({getattr(sdk, '__version__', '-')}) en "
                           f"{assistant.packages_dir()}")

    # 5) conversación completa por el panel, con la API simulada en local
    if sdk is not None:
        srv, seen = fake_api()
        panel = docks[0].widget() and assistant._DOCK[1]
        panel._client = sdk.Anthropic(api_key="prueba", base_url=f"http://127.0.0.1:{srv.server_address[1]}",
                                      max_retries=0)
        panel._ready = lambda: True
        panel.input.setPlainText("¿Qué me falta?")
        panel.send()
        t0 = time.time()
        while panel.busy and time.time() - t0 < 60:
            pump(50)
        txt = panel.view.toPlainText()
        check("te queda el informe" in txt and "estado_proyecto" in txt, "conversación por el panel")
        if len(seen) == 2:
            body = seen[1]
            check(body["model"] == "claude-opus-5-5" and body["thinking"] == {"type": "adaptive"}
                  and body["messages"][2]["content"][0]["type"] == "tool_result", "petición a la API bien formada")
    App.closeDocument(doc.Name)


try:
    run()
except Exception:
    FAIL.append("excepción:\n" + traceback.format_exc())
with open(OUTF, "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG + ["FALLO " + f for f in FAIL] +
                       ["RESULTADO: " + ("TODO OK" if not FAIL else f"FALLOS {len(FAIL)}")]) + "\n")
os._exit(0)
