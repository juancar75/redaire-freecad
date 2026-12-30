# SPDX-License-Identifier: GPL-3.0-or-later
"""Asistente Claude: bucle de conversación, permiso antes de cambiar, MCP y puente con FreeCAD.

Sin red ni clave: el cliente de la API es falso. El puente MCP se prueba de verdad (HTTP en 127.0.0.1) con el
FreeCAD simulado.
"""
import io
import json
import os
import sys
import threading
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from redaire.core import assistant as core  # noqa: E402


def _resp(stop, *blocks):
    return {"stop_reason": stop, "content": list(blocks)}


def _tool_use(tid, name, args=None):
    return {"type": "tool_use", "id": tid, "name": name, "input": args or {}}


def _text(t):
    return {"type": "text", "text": t}


def _fake(responses):
    sent = []

    def call(messages):
        sent.append(json.loads(json.dumps(messages)))
        return responses.pop(0)
    return call, sent


# ------------------------------------------------------------------ bucle de conversación
def test_mira_el_modelo_y_contesta():
    call, sent = _fake([
        _resp("tool_use", {"type": "thinking", "thinking": "", "signature": "x"},
              _tool_use("t1", "estado_proyecto"), _tool_use("t2", "avisos")),
        _resp("end_turn", _text("Te falta colocar las rejillas.")),
    ])
    used = []
    conv = core.Conversation(call, lambda n, a: used.append(n) or f"resultado de {n}")
    events = []
    out = conv.ask("¿qué me falta?", events.append)
    assert out == "Te falta colocar las rejillas."
    assert used == ["estado_proyecto", "avisos"]
    # todos los resultados en UN mensaje y el pensamiento vuelve tal cual (la API lo exige)
    results = conv.messages[2]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2"] and not any(r.get("is_error") for r in results)
    assert conv.messages[1]["content"][0] == {"type": "thinking", "thinking": "", "signature": "x"}
    # el historial solo crece: la segunda petición empieza igual que la primera
    assert sent[1][:1] == sent[0]
    assert [e.kind for e in events][-1] == "fin" and any(e.kind == "herramienta" for e in events)


def test_sin_permiso_no_hace_nada_y_se_lo_dice_a_claude():
    call, _ = _fake([_resp("tool_use", _tool_use("t1", "calcular")),
                     _resp("end_turn", _text("Vale, no recalculo."))])

    def run(name, args):
        raise core.Denied("El técnico ha dicho que no.")
    conv = core.Conversation(call, run)
    conv.ask("calcula")
    r = conv.messages[2]["content"][0]
    assert r["is_error"] and "no" in r["content"]


def test_error_de_herramienta_vuelve_a_claude():
    call, _ = _fake([_resp("tool_use", _tool_use("t1", "resultados_red", {"red": "X"})),
                     _resp("end_turn", _text("No existe."))])
    conv = core.Conversation(call, lambda n, a: 1 / 0)
    conv.ask("resultados de X")
    assert conv.messages[2]["content"][0]["is_error"]


def test_rechazo_y_respuesta_cortada_se_avisan():
    for stop in ("refusal", "max_tokens"):
        call, _ = _fake([_resp(stop)])
        ev = []
        core.Conversation(call, lambda n, a: "").ask("hola", ev.append)
        assert any(e.kind == "error" for e in ev)


def test_no_da_vueltas_sin_fin():
    call, _ = _fake([_resp("tool_use", _tool_use(f"t{i}", "avisos")) for i in range(core.MAX_TURNS)])
    ev = []
    core.Conversation(call, lambda n, a: "").ask("hola", ev.append)
    assert any(e.kind == "error" and "vueltas" in e.text for e in ev)


def test_peticion_a_la_api():
    req = core.api_request([{"role": "user", "content": "hola"}])
    assert req["model"] == "claude-opus-5-5"
    assert req["thinking"] == {"type": "adaptive"} and "budget_tokens" not in json.dumps(req)
    assert "temperature" not in req and "tool_choice" not in req
    assert req["output_config"]["effort"] == "medium"
    assert {t["name"] for t in req["tools"]} == set(core.BY_NAME)
    assert req["extra_body"] == {"fallbacks": "default"} and req["betas"] == [core.FALLBACK_BETA]
    # las que cambian el modelo son exactamente las que piden permiso
    assert {t.name for t in core.TOOLS if t.modifica} == {"calcular", "crear_locales", "trazar_local", "imagen_local", "lanzar_herramienta"}


def test_instrucciones_acompanan_al_tecnico():
    for frase in ("acompaña siempre al técnico", "pregúntalo", "No inventes datos", "piden permiso"):
        assert frase in core.SYSTEM


def test_texto_del_permiso():
    t = core.confirm_text("lanzar_herramienta", {"boton": "RedAire_Floors"}, {"RedAire_Floors": "Plantas"})
    assert "«Plantas»" in t and "RedAire_Floors" in t
    assert "Ctrl+Z" in core.confirm_text("calcular", {})


# ------------------------------------------------------------------ MCP
def test_mcp_basico():
    def call_tool(name, args):
        if name == "calcular":
            raise RuntimeError("El técnico ha dicho que no.")
        return "ok " + name
    init = core.mcp_handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                            "params": {"protocolVersion": "2025-06-18"}}, call_tool, "9.9")
    assert init["result"]["protocolVersion"] == "2025-06-18"
    assert init["result"]["serverInfo"] == {"name": "redaire", "version": "9.9"}
    assert core.mcp_handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, call_tool) is None
    tools = core.mcp_handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, call_tool)["result"]["tools"]
    by = {t["name"]: t for t in tools}
    assert by["calcular"]["annotations"]["readOnlyHint"] is False
    assert by["avisos"]["annotations"]["readOnlyHint"] is True
    ok = core.mcp_handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                          "params": {"name": "avisos", "arguments": {}}}, call_tool)["result"]
    assert ok == {"content": [{"type": "text", "text": "ok avisos"}], "isError": False}
    no = core.mcp_handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                          "params": {"name": "calcular"}}, call_tool)["result"]
    assert no["isError"] and "no" in no["content"][0]["text"]
    assert "error" in core.mcp_handle({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                                       "params": {"name": "borrar_todo"}}, call_tool)
    assert core.mcp_handle({"jsonrpc": "2.0", "id": 6, "method": "x"}, call_tool)["error"]["code"] == -32601


def test_mcp_stdio_sin_freecad_abierto(tmp_path, monkeypatch):
    from redaire import mcp_stdio
    monkeypatch.setattr(mcp_stdio, "BRIDGE_FILE", str(tmp_path / "no.json"))
    monkeypatch.setattr(mcp_stdio.bridge_call, "__defaults__", (str(tmp_path / "no.json"), 5.0))
    lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
             {"jsonrpc": "2.0", "method": "notifications/initialized"},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "avisos", "arguments": {}}}]
    out = io.StringIO()
    mcp_stdio.main(io.StringIO("\n".join(json.dumps(x) for x in lines) + "\nbasura\n"), out)
    resp = [json.loads(x) for x in out.getvalue().splitlines()]
    assert [r["id"] for r in resp] == [1, 2, None]
    assert resp[1]["result"]["isError"] and "Asistente Claude" in resp[1]["result"]["content"][0]["text"]
    assert resp[2]["error"]["code"] == -32700


def test_configuracion_de_claude_desktop_no_borra_lo_que_hay():
    old = {"mcpServers": {"otro": {"command": "x"}}, "tema": "oscuro"}
    new = core.desktop_config("C:/FreeCAD/bin/python.exe", "C:/Mod/RedAire/redaire/mcp_stdio.py", old)
    assert new["mcpServers"]["otro"] == {"command": "x"} and new["tema"] == "oscuro"
    assert new["mcpServers"]["redaire"]["args"] == ["C:/Mod/RedAire/redaire/mcp_stdio.py"]
    assert "redaire" not in old["mcpServers"]


# ------------------------------------------------------------------ con FreeCAD simulado
@pytest.fixture()
def gui(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, os.path.join(ROOT, "tests", "fake_freecad"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import FreeCAD as App
    from redaire.gui import assistant
    params = {}

    class _P:
        def GetString(self, k, d=""):
            return params.get(k, d)

        def SetString(self, k, v):
            params[k] = v
    monkeypatch.setattr(App, "ParamGet", lambda path: _P(), raising=False)
    monkeypatch.setattr(assistant, "BRIDGE_FILE", str(tmp_path / "mcp.json"))
    yield assistant
    assistant.stop_bridge()


def test_herramientas_sobre_la_oficina(gui):
    import FreeCAD as App
    from redaire.gui.demo import build_demo
    App.ActiveDocument = build_demo()
    est = gui.RUN["estado_proyecto"]({})
    assert "Redes:" in est and "Pasos" in est and "2450" in est
    res = gui.RUN["resultados_red"]({})
    assert "### Tramos" in res and "### Terminales" in res
    assert "No encuentro" in gui.RUN["resultados_red"]({"red": "no-existe"})
    bots = gui.RUN["listar_botones"]({})
    assert "Asistente Claude" in bots and "Calcular red" in bots
    assert "RedAire_Riser" in gui.RUN["buscar_ayuda"]({"texto": "montante"})
    assert "No existe" in gui.RUN["lanzar_herramienta"]({"boton": "RedAire_Update"})


def test_sin_documento_lo_dice(gui):
    import FreeCAD as App
    App.ActiveDocument = None
    with pytest.raises(RuntimeError, match="documento"):
        gui.RUN["estado_proyecto"]({})


def test_cambios_solo_con_permiso(gui, monkeypatch):
    import FreeCAD as App
    from redaire.gui.demo import build_demo
    App.ActiveDocument = build_demo()
    monkeypatch.setattr(gui, "ask_permission", lambda n, a: False)
    with pytest.raises(core.Denied):
        gui.run_tool("calcular", {})
    monkeypatch.setattr(gui, "ask_permission", lambda n, a: True)
    assert "Redes:" in gui.run_tool("calcular", {})
    assert "Redes:" in gui.run_tool("estado_proyecto", {})         # leer no pregunta


def _in_thread(fn, gui):
    """Llama a fn en otro hilo mientras este (el «de la interfaz») vacía la cola, como hace el temporizador."""
    box = {}

    def run():
        try:
            box["v"] = fn()
        except Exception as e:
            box["e"] = e
    th = threading.Thread(target=run, daemon=True)
    th.start()
    t0 = time.time()
    while th.is_alive() and time.time() - t0 < 20:
        gui._drain()
        time.sleep(0.01)
    if "e" in box:
        raise box["e"]
    return box["v"]


def test_puente_mcp_de_verdad(gui, monkeypatch):
    import FreeCAD as App
    from redaire import mcp_stdio
    from redaire.gui.demo import build_demo
    App.ActiveDocument = build_demo()
    port = gui.start_bridge()
    info = json.load(open(gui.BRIDGE_FILE))
    assert info["port"] == port and len(info["token"]) > 20
    text = _in_thread(lambda: mcp_stdio.bridge_call("avisos", {}, gui.BRIDGE_FILE), gui)
    assert "avisos" in text.lower() or "- " in text
    monkeypatch.setattr(gui, "ask_permission", lambda n, a: False)
    with pytest.raises(RuntimeError, match="no"):
        _in_thread(lambda: mcp_stdio.bridge_call("calcular", {}, gui.BRIDGE_FILE), gui)
    # sin la clave del fichero, FreeCAD no hace caso
    bad = dict(info, token="otra")
    p = gui.BRIDGE_FILE + ".mala"
    json.dump(bad, open(p, "w"))
    with pytest.raises(RuntimeError):
        _in_thread(lambda: mcp_stdio.bridge_call("avisos", {}, p), gui)
    gui.stop_bridge()
    assert not os.path.exists(gui.BRIDGE_FILE)


def test_escribe_configuracion_de_claude_desktop(gui, tmp_path):
    p = tmp_path / "Claude" / "claude_desktop_config.json"
    p.parent.mkdir()
    p.write_text(json.dumps({"mcpServers": {"otro": {"command": "x"}}}), encoding="utf-8")
    gui.write_desktop_config(str(p))
    cfg = json.loads(p.read_text(encoding="utf-8"))
    assert set(cfg["mcpServers"]) == {"otro", "redaire"}
    assert cfg["mcpServers"]["redaire"]["args"][0].endswith("mcp_stdio.py")
    assert (tmp_path / "Claude" / "claude_desktop_config.json.bak").exists()


def test_panel_con_api_falsa(gui, monkeypatch):
    """El panel envía en otro hilo, la herramienta corre en el de la interfaz y la respuesta sale en el chat."""
    import FreeCAD as App
    from redaire.gui.demo import build_demo
    App.ActiveDocument = build_demo()
    panel = gui.start()
    call, _ = _fake([_resp("tool_use", _tool_use("t1", "estado_proyecto")),
                     _resp("end_turn", _text("Todo calculado: te queda sacar el informe."))])
    monkeypatch.setattr(panel, "_ready", lambda: True)
    monkeypatch.setattr(panel.conv, "call", call)
    panel.input.setPlainText("¿qué me falta?")
    panel.send()
    t0 = time.time()
    while panel.busy and time.time() - t0 < 20:
        gui._drain()
        time.sleep(0.01)
    txt = panel.view.toPlainText()
    assert "¿qué me falta?" in txt and "estado_proyecto" in txt and "sacar el informe" in txt
    assert panel.send_btn.isEnabled()


def test_vias_para_instalar_anthropic(gui, monkeypatch):
    """Si FreeCAD no trae pip: ensurepip, y si no, el pip de otro Python bajando ruedas para FreeCAD."""
    import shutil
    monkeypatch.setattr(gui, "freecad_python", lambda: "/opt/freecad/bin/python")
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/python3" if n == "python3" else None)
    cmds = gui.pip_attempts("/tmp/paquetes")
    assert cmds[0][:3] == ["/opt/freecad/bin/python", "-m", "pip"] and "--target" in cmds[0]
    assert cmds[1][1:3] == ["-m", "ensurepip"] and cmds[2] == cmds[0]
    other = cmds[3]
    assert other[0] == "/usr/bin/python3" and "--only-binary=:all:" in other and "--python-version" in other
    assert gui._platform_tags("win-amd64") == ["win_amd64"]
    assert "manylinux2014_x86_64" in gui._platform_tags("linux-x86_64")
