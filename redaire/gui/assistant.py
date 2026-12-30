# SPDX-License-Identifier: GPL-3.0-or-later
"""Panel «RedAire · Asistente Claude» y puente MCP para Claude Desktop / Claude Code.

* **Panel**: una ventana acoplable con el chat. El técnico pregunta en español; Claude mira el documento
  con las herramientas de ``core/assistant.py`` (estado, resultados, avisos, botones, ayuda) y, si hace falta
  cambiar algo (calcular, abrir una herramienta), **FreeCAD pregunta antes** «¿Lo hago?».
* **Puente MCP**: al marcar «Conectar con Claude Desktop», FreeCAD escucha en 127.0.0.1 (puerto al azar y
  clave en ``~/.redaire/mcp.json``) y ``redaire/mcp_stdio.py`` reenvía ahí las llamadas de Claude Desktop o
  Claude Code. Las herramientas son las mismas y el permiso también se pide en FreeCAD.

La clave de la API de Claude la pone el técnico en el panel (se guarda en las preferencias de FreeCAD de su
equipo, nunca en el repositorio ni en el documento). Sin clave, vale ``ANTHROPIC_API_KEY`` o el acceso de
``ant auth login``. La biblioteca ``anthropic`` se instala la primera vez desde el propio panel.

Todo lo que toca FreeCAD se hace en el hilo de la interfaz: la petición a Claude va en un hilo aparte y las
herramientas vuelven al hilo de la interfaz por una cola que vacía un temporizador (``call_in_gui``).
"""
from __future__ import annotations

import html
import json
import os
import queue
import secrets
import sys
import threading

import FreeCAD as App
import FreeCADGui as Gui

from ..core import assistant as core
from . import objects
from .qt import QtCore, QtWidgets

PARAMS = "User parameter:BaseApp/Preferences/Mod/RedAire"
KEY_PARAM = "ClaudeApiKey"
MODEL_PARAM = "ClaudeModelo"
COMMAND = "RedAire_Assistant"
BRIDGE_FILE = os.path.join(os.path.expanduser("~"), ".redaire", "mcp.json")
SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mcp_stdio.py")

_DOCK = None                 # (QDockWidget, AssistantPanel)
_QUEUE: "queue.Queue" = queue.Queue()
_TIMER = None
_MAIN = threading.main_thread()
_BRIDGE = {"server": None, "thread": None}


# ================================================================== hilo de la interfaz
def _drain():
    """Ejecuta en el hilo de la interfaz lo que piden los otros hilos (temporizador cada 100 ms)."""
    while True:
        try:
            fn, args, done, box = _QUEUE.get_nowait()
        except queue.Empty:
            return
        try:
            box["value"] = fn(*args)
        except BaseException as e:            # el error vuelve al hilo que lo pidió
            box["error"] = e
        if done is not None:
            done.set()


def _ensure_timer():
    global _TIMER
    if _TIMER is None:
        _TIMER = QtCore.QTimer()
        _TIMER.timeout.connect(_drain)
        _TIMER.start(100)


def call_in_gui(fn, *args, wait=True):
    """Llama a ``fn`` en el hilo de la interfaz y espera su resultado (o lo encola y sigue: wait=False)."""
    if threading.current_thread() is _MAIN:
        return fn(*args)
    done, box = (threading.Event() if wait else None), {}
    _QUEUE.put((fn, args, done, box))
    if not wait:
        return None
    done.wait()
    if "error" in box:
        raise box["error"]
    return box.get("value")


# ================================================================== herramientas sobre el documento
def _doc():
    doc = App.ActiveDocument
    if doc is None:
        raise RuntimeError("No hay ningún documento abierto en FreeCAD. Pide al técnico que abra o cree uno "
                           "(o que pulse «Empezar» en la barra RedAire).")
    return doc


def _ambiente(doc):
    from . import ambientes
    key = ambientes.current(doc)
    return key, ambientes.AMBIENTES.get(key, ("sin elegir", "", False))[0]


def _networks(doc):
    return [o for o in doc.Objects if objects.proxy_type(o) == "RedAire_Network"]


def tool_estado_proyecto(args):
    """estado_proyecto: ambiente, plantas, equipos, redes y pasos."""
    from ..core import guide
    from . import floors as fl
    from . import guide_panel
    doc = _doc()
    key, amb = _ambiente(doc)
    out = [f"Documento: {doc.Label}", f"Ambiente: {amb}" + (f" ({key})" if key else
                                                           " (aún no elegido: botón «Ambiente del proyecto»)")]
    fls = fl.floors(doc)
    if fls:
        rows = []
        for f in fls:
            libre = getattr(f, "AlturaLibre", "")
            libre = getattr(libre, "Value", libre)
            rows.append([f.Label, f"{float(f.Cota):.0f}", f"{float(libre):.0f}" if libre not in ("", None) else "-"])
        out.append("Plantas:\n" + core.table(["Planta", "Cota (mm)", "Altura libre (mm)"], rows))
    else:
        out.append("Plantas: ninguna (botón «Plantas» para crearlas).")
    eq = [o.Label for o in doc.Objects if objects.proxy_type(o) in ("RedAire_Source", "RedAire_Recovery")]
    out.append("Equipos: " + (", ".join(eq) if eq else "ninguno"))
    rows = []
    for n in _networks(doc):
        res = objects.RESULTS.get(n.Name, (None, None))[1]
        rows.append([n.Label, getattr(n, "TipoRed", ""), getattr(n, "Planta", ""), getattr(n, "Estado", ""),
                     f"{res.q_total:.0f}" if res else "-",
                     f"{res.dp_critical:.0f}" if res is not None and res.dp_critical is not None else "-",
                     len(res.terminals) if res else "-", len(res.warnings) if res else "-"])
    out.append("Redes:\n" + core.table(["Red", "Tipo", "Planta", "Estado", "Q (m³/h)", "ΔP crítico (Pa)",
                                        "Terminales", "Avisos"], rows) if rows else "Redes: ninguna calculada.")
    st = guide_panel.state(doc)
    done = guide.done_steps(st)
    steps = guide.steps_for(key)
    out.append("Pasos (panel Pasos):\n" + "\n".join(
        f"- [{'x' if done.get(s.key) else ' '}] {s.title}{' (opcional)' if s.optional else ''} → botón {s.command}"
        for s in steps))
    from .commands import next_hint
    hint = next_hint(doc)
    if hint:
        out.append(hint)
    return "\n\n".join(out)


def tool_resultados_red(args):
    """resultados_red: tablas de una red calculada."""
    doc = _doc()
    nets = [n for n in _networks(doc) if n.Name in objects.RESULTS]
    if not nets:
        return "No hay ninguna red calculada todavía. Hay que dibujar el conducto y calcular (botón «Calcular red»)."
    want = str(args.get("red", "") or "").strip().lower()
    pick = [n for n in nets if want and want in (n.Label.lower(), n.Name.lower())] or \
        [n for n in nets if want and want in n.Label.lower()] or ([] if want else nets[:1])
    if not pick:
        return "No encuentro esa red. Redes calculadas: " + ", ".join(n.Label for n in nets)
    n = pick[0]
    net, res = objects.RESULTS[n.Name]
    return core.network_text(n.Label, res, getattr(net, "settings", None))


def tool_avisos(args):
    """avisos: todos los avisos de todas las redes."""
    doc = _doc()
    out = []
    for n in _networks(doc):
        if n.Name not in objects.RESULTS:
            continue
        res = objects.RESULTS[n.Name][1]
        out += [f"- {n.Label}: {w}" for w in res.warnings]
    return "\n".join(out) if out else "Sin avisos en las redes calculadas."


def _visible_commands():
    """{nombre: (menú, tooltip, atajo, [barras])} de los botones que se ven en el perfil y ambiente actuales."""
    from . import profiles, toolbars
    from .commands import COMMANDS
    doc = App.ActiveDocument
    amb = _ambiente(doc)[0] if doc is not None else ""
    prof = profiles.current()
    bars = toolbars.visible(prof, amb)
    off = set(toolbars.hidden_commands(prof, amb))
    out = {}
    for name, c in COMMANDS.items():
        if name in off or not getattr(c, "MENU", ""):
            continue
        tb = [t for t, cs in toolbars.GROUPS if name in cs and t in bars]
        out[name] = (c.MENU, getattr(c, "TIP", ""), getattr(c, "ACCEL", ""), tb)
    return out


def tool_listar_botones(args):
    """listar_botones: botones del ambiente con su explicación."""
    rows = [[n, m, a or "", ", ".join(tb) or "menú RedAire", t] for n, (m, t, a, tb) in _visible_commands().items()]
    return core.table(["Botón", "Nombre", "Atajo", "Barra", "Qué hace"], rows, limit=200)


def tool_buscar_ayuda(args):
    """buscar_ayuda: botones y párrafos de la hoja de ayuda."""
    from ..core import helpdoc
    from . import whatsthis
    text = str(args.get("texto", "") or "")
    cmds = whatsthis.commands()
    hits = helpdoc.find(cmds, text)[:8]
    md = whatsthis.sheet_md()
    out = []
    for n in hits:
        menu, tip = cmds[n]
        paras = helpdoc.sheet_paragraphs(md, menu, limit=2)
        out.append(f"### {menu} ({n})\n{tip}" + ("\n" + "\n".join(paras) if paras else ""))
    for title in helpdoc.find_topics(md, text)[:4]:
        body = dict(helpdoc.topics(md)).get(title, "")
        out.append(f"### Tema: {title}\n{body[:1500]}")
    return "\n\n".join(out) if out else f"No hay nada en la ayuda sobre «{text}». Prueba con otras palabras."


def tool_calcular(args):
    """calcular: recalcula todas las redes (un paso de deshacer)."""
    from .commands import auto_calculate
    doc = _doc()
    if auto_calculate(doc) is None:
        return "No hay ninguna ruta dibujada: primero se coloca el equipo y se dibuja el conducto."
    return tool_estado_proyecto({})


def tool_lanzar_herramienta(args):
    """lanzar_herramienta: abre un botón de RedAire (la herramienta guía al técnico)."""
    from .commands import COMMANDS
    b = str(args.get("boton", "") or "")
    if b not in COMMANDS or b in core.NO_LAUNCH:
        return f"No existe el botón {b} (o el asistente no puede abrirlo). Usa listar_botones."
    if b not in _visible_commands():
        return f"El botón {b} no se usa en el ambiente de este documento."
    try:
        Gui.runCommand(b)
    except Exception:
        COMMANDS[b].Activated()
    return (f"Abierta «{COMMANDS[b].MENU}». La herramienta va pidiendo sus datos al técnico en FreeCAD; "
            "cuando termine, mira el estado otra vez.")


def _lectura(args):
    """Lectura del plano de la planta que dice la orden."""
    from . import floors, plano_locales, trazar
    doc, p = _doc(), str(args.get("planta", "") or "")
    return doc, plano_locales.leer(doc, trazar._busca(floors.floors(doc), p, "planta") if p else None, float(args.get("hueco_m", 0) or 0))


def tool_leer_plano(args):
    """leer_plano: locales, ventanas y vigas que se ven en el plano, y lo que hay que preguntar."""
    from . import plano_locales
    try:
        return plano_locales.texto(_lectura(args)[1])
    except plano_locales.Duda as e:
        return str(e)


def tool_crear_locales(args):
    """crear_locales: los locales leídos, con el nombre y las alturas que dice el técnico."""
    from . import plano_locales
    try:
        doc, lec = _lectura(args)
        return plano_locales.crear(doc, lec, plano_locales.numeros(str(args.get("locales", "") or ""), lec),
                                   float(args.get("altura_libre_m", 0) or 0), float(args.get("altura_vigas_m", 0) or 0),
                                   str(args.get("capa_vigas", "") or ""))
    except plano_locales.Duda as e:
        return f"No se ha creado nada. Pregunta al técnico: {e}"


def tool_ver_locales(args):
    """ver_locales: locales con sus paredes, su aire y las máquinas."""
    from . import trazar
    return trazar.texto_locales(_doc())


def _orden(args):
    """Orden de «Trazar local» con lo que ha dicho el técnico (lo que no se conoce se dice, no se ignora)."""
    from dataclasses import fields
    from . import trazar
    tipos = {f.name: type(f.default) for f in fields(trazar.Orden)}
    malos = [k for k in args if k not in tipos]
    if malos:
        raise trazar.Duda(f"No conozco estos datos: {', '.join(malos)}.")
    return trazar.Orden(**{k: tipos[k](v) for k, v in args.items() if v not in (None, "")})


def tool_trazar_local(args):
    """trazar_local: dibuja el local como dice el técnico; si falta algo, devuelve la pregunta."""
    from . import trazar
    try:
        return trazar.trazar(_doc(), _orden(args))
    except trazar.Duda as e:
        return f"No se ha dibujado nada. Pregunta al técnico: {e}"


def tool_imagen_local(args):
    """imagen_local: guarda la imagen y devuelve su ruta."""
    from . import clima_local, trazar
    doc = _doc()
    try:
        lc = trazar._busca(clima_local.locales(doc), str(args.get("local", "") or ""), "local")
        return "Imagen guardada en " + trazar.imagen(doc, lc, str(args.get("ruta", "") or ""),
                                                     str(args.get("vista", "") or "planta"))
    except trazar.Duda as e:
        return str(e)


RUN = {
    "leer_plano": tool_leer_plano,
    "crear_locales": tool_crear_locales,
    "ver_locales": tool_ver_locales,
    "trazar_local": tool_trazar_local,
    "imagen_local": tool_imagen_local,
    "estado_proyecto": tool_estado_proyecto,
    "resultados_red": tool_resultados_red,
    "avisos": tool_avisos,
    "listar_botones": tool_listar_botones,
    "buscar_ayuda": tool_buscar_ayuda,
    "calcular": tool_calcular,
    "lanzar_herramienta": tool_lanzar_herramienta,
}


def ask_permission(name, args) -> bool:
    """«¿Lo hago?» antes de una herramienta que cambia el modelo."""
    from .commands import COMMANDS
    menus = {n: getattr(c, "MENU", "") for n, c in COMMANDS.items()}
    box = QtWidgets.QMessageBox(Gui.getMainWindow())
    box.setIcon(QtWidgets.QMessageBox.Question)
    box.setWindowTitle("RedAire · Asistente Claude")
    box.setText(core.confirm_text(name, args, menus) + "\n\n¿Lo hago?")
    box.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
    box.setDefaultButton(QtWidgets.QMessageBox.No)
    return box.exec() == QtWidgets.QMessageBox.Yes


def run_tool(name, args):
    """Ejecuta una herramienta en el hilo de la interfaz (pidiendo permiso si cambia el modelo)."""
    tool = core.BY_NAME.get(name)
    if tool is None:
        raise RuntimeError(f"Herramienta desconocida: {name}")

    def go():
        if tool.modifica and not ask_permission(name, args):
            raise core.Denied("El técnico ha dicho que no. No lo repitas; explícale cómo hacerlo él "
                              "si lo necesita.")
        return RUN[name](args)
    return call_in_gui(go)


# ================================================================== clave y biblioteca de Claude
def _params():
    return App.ParamGet(PARAMS)


def api_key() -> str:
    return _params().GetString(KEY_PARAM, "")


def set_api_key(k: str) -> None:
    _params().SetString(KEY_PARAM, (k or "").strip())


def model() -> str:
    return _params().GetString(MODEL_PARAM, "") or core.MODEL


def packages_dir() -> str:
    """Carpeta propia de RedAire para bibliotecas de Python (fuera del repositorio y del Mod)."""
    return os.path.join(App.getUserAppDataDir(), "AdditionalPythonPackages", "redaire")


def freecad_python() -> str:
    """El Python de FreeCAD (en Windows, python.exe junto a FreeCAD.exe)."""
    import shutil
    exe = sys.executable or ""
    base = os.path.basename(exe).lower()
    if base.startswith("python"):
        return exe
    d = os.path.dirname(exe)
    for n in ("python.exe", "python3", "python"):
        p = os.path.join(d, n)
        if os.path.isfile(p):
            return p
    return shutil.which("python3") or shutil.which("python") or exe


def load_sdk():
    """``anthropic`` si está (en el Python de FreeCAD o en la carpeta de RedAire); None si no."""
    d = packages_dir()
    if os.path.isdir(d) and d not in sys.path:
        sys.path.append(d)
    try:
        import anthropic
        return anthropic
    except ImportError:
        return None


def _platform_tags(plat: str) -> list:
    """Etiquetas de rueda (wheel) de pip para la plataforma del Python de FreeCAD."""
    plat = plat.replace("-", "_").replace(".", "_")
    if plat.startswith("linux_"):
        arch = plat[len("linux_"):]
        return [f"manylinux_2_28_{arch}", f"manylinux_2_17_{arch}", f"manylinux2014_{arch}"]
    return [plat]


def pip_attempts(target: str, pkg: str = "anthropic") -> list:
    """Comandos para instalar ``pkg`` en ``target``, en orden: pip de FreeCAD; ensurepip y pip de FreeCAD;
    y por último el pip de otro Python del equipo bajando las ruedas de la versión y plataforma de FreeCAD
    (FreeCAD no siempre trae pip)."""
    import shutil
    import sysconfig
    fc = freecad_python()
    own = [fc, "-m", "pip", "install", "--upgrade", "--target", target, pkg]
    out = [own, [fc, "-m", "ensurepip", "--upgrade"], own]
    ver = f"{sys.version_info[0]}.{sys.version_info[1]}"
    plat = []
    for t in _platform_tags(sysconfig.get_platform()):
        plat += ["--platform", t]
    for other in (shutil.which("py"), shutil.which("python3"), shutil.which("python")):
        if other and os.path.abspath(other) != os.path.abspath(fc):
            out.append([other, "-m", "pip", "install", "--upgrade", "--target", target, "--only-binary=:all:",
                        "--python-version", ver, "--implementation", "cp"] + plat + [pkg])
            break
    return out


def install_sdk(parent=None) -> bool:
    """Instala ``anthropic`` con pip en la carpeta de RedAire (pregunta antes). Prueba varias vías."""
    import subprocess
    r = QtWidgets.QMessageBox.question(
        parent, "RedAire · Asistente Claude",
        "Para hablar con Claude hace falta la biblioteca «anthropic» (oficial de Anthropic). "
        f"Se instala una vez, con pip, en:\n{packages_dir()}\n\n¿La instalo ahora? Tarda menos de un minuto.")
    if r != QtWidgets.QMessageBox.Yes:
        return False
    os.makedirs(packages_dir(), exist_ok=True)
    log = []
    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
    try:
        for cmd in pip_attempts(packages_dir()):
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            except Exception as e:
                log.append(f"{' '.join(cmd)}\n{e}")
                continue
            if p.returncode == 0 and "install" in cmd:
                break
            if p.returncode != 0:
                log.append(f"{' '.join(cmd)}\n{(p.stderr or p.stdout)[-600:]}")
        else:
            QtWidgets.QMessageBox.warning(parent, "RedAire · Asistente Claude",
                                          "No se ha podido instalar «anthropic». Esto es lo que ha pasado:\n\n" +
                                          "\n\n".join(log)[-2500:])
            return False
    finally:
        QtWidgets.QApplication.restoreOverrideCursor()
    return load_sdk() is not None


def ask_key(parent=None) -> bool:
    """Pide la clave de la API de Claude (se guarda en las preferencias de FreeCAD de este equipo)."""
    k, ok = QtWidgets.QInputDialog.getText(
        parent, "RedAire · Clave de Claude",
        "Clave de la API de Claude (empieza por sk-ant-). Se saca en console.anthropic.com → API keys.\n"
        "Se guarda solo en este equipo, en las preferencias de FreeCAD (user.cfg), no en el proyecto.\n"
        "Déjala vacía para usar ANTHROPIC_API_KEY o «ant auth login».",
        QtWidgets.QLineEdit.Password, api_key())
    if ok:
        set_api_key(k)
    return ok


def make_client():
    """Cliente de la API (o None, tras decir al técnico qué falta)."""
    sdk = load_sdk()
    if sdk is None:
        return None
    k = api_key()
    try:
        return sdk.Anthropic(api_key=k) if k else sdk.Anthropic()
    except Exception:
        return None


# ================================================================== puente MCP (Claude Desktop / Code)
def bridge_running() -> bool:
    return _BRIDGE["server"] is not None


def start_bridge() -> int:
    """Escucha en 127.0.0.1 (puerto libre) y apunta puerto y clave en ~/.redaire/mcp.json. Devuelve el puerto."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    if bridge_running():
        return _BRIDGE["server"].server_address[1]
    _ensure_timer()
    token = secrets.token_urlsafe(24)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):          # sin ruido en la consola de FreeCAD
            pass

        def _send(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path != "/tool" or self.headers.get("Authorization", "") != "Bearer " + token:
                return self._send(403, {"error": "sin permiso"})
            try:
                n = int(self.headers.get("Content-Length", "0"))
                req = json.loads(self.rfile.read(n).decode("utf-8"))
                name, args = req.get("name", ""), req.get("arguments") or {}
                call_in_gui(_log_external, name, args, wait=False)
                text = run_tool(name, args)
                return self._send(200, {"text": text})
            except core.Denied as e:
                return self._send(200, {"error": str(e)})
            except Exception as e:
                return self._send(200, {"error": f"{type(e).__name__}: {e}"})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    th = threading.Thread(target=srv.serve_forever, name="RedAire MCP", daemon=True)
    th.start()
    _BRIDGE.update(server=srv, thread=th)
    os.makedirs(os.path.dirname(BRIDGE_FILE), exist_ok=True)
    with open(BRIDGE_FILE, "w", encoding="utf-8") as f:
        json.dump({"port": srv.server_address[1], "token": token, "pid": os.getpid()}, f)
    try:
        os.chmod(BRIDGE_FILE, 0o600)
    except OSError:
        pass
    return srv.server_address[1]


def stop_bridge() -> None:
    srv = _BRIDGE["server"]
    if srv is not None:
        srv.shutdown()
        srv.server_close()
    _BRIDGE.update(server=None, thread=None)
    try:
        os.remove(BRIDGE_FILE)
    except OSError:
        pass


def _log_external(name, args):
    if _DOCK is not None:
        _DOCK[1].add("tool", f"Claude Desktop usa «{name}»" + (f" {json.dumps(args, ensure_ascii=False)}" if args else ""))


def desktop_config_path() -> str:
    """Dónde guarda Claude Desktop su configuración en este sistema."""
    if sys.platform.startswith("win"):
        return os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Claude", "claude_desktop_config.json")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Claude/claude_desktop_config.json")
    return os.path.expanduser("~/.config/Claude/claude_desktop_config.json")


def write_desktop_config(path: str = "") -> str:
    """Añade «redaire» a la configuración de Claude Desktop (copia .bak de la anterior). Devuelve la ruta."""
    path = path or desktop_config_path()
    old = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        old = json.loads(raw) if raw.strip() else {}
        with open(path + ".bak", "w", encoding="utf-8") as f:
            f.write(raw)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(core.desktop_config(freecad_python(), SCRIPT, old), f, indent=2, ensure_ascii=False)
    return path


def claude_code_command() -> str:
    """Línea para añadir el servidor a Claude Code."""
    return f'claude mcp add redaire -- "{freecad_python()}" "{SCRIPT}"'


# ================================================================== hilo de la conversación
class _Worker(threading.Thread):
    """Hace la pregunta a Claude fuera del hilo de la interfaz (si no, FreeCAD se congela)."""

    def __init__(self, panel, text):
        super().__init__(name="RedAire Claude", daemon=True)
        self.panel, self.text = panel, text

    def run(self):
        def emit(ev):
            call_in_gui(self.panel.on_event, ev, wait=False)
        try:
            self.panel.conv.ask(self.text, emit)
        except Exception as e:                       # error de red o de la API: se dice y se sigue
            msg = f"{type(e).__name__}: {e}"
            if "authentication" in msg.lower() or "api_key" in msg.lower() or "401" in msg:
                msg = "La clave de Claude no vale o falta. Pulsa «Clave…» y ponla de nuevo.\n" + msg
            emit(core.Event("error", msg))
            emit(core.Event("fin", ""))


# ================================================================== panel
class AssistantPanel:
    """Chat con Claude dentro de FreeCAD."""

    def __init__(self):
        from . import whatsthis
        self.form = QtWidgets.QWidget()
        self.form.setObjectName("RedAireAsistente")
        lay = QtWidgets.QVBoxLayout(self.form)
        top = QtWidgets.QHBoxLayout()
        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        top.addWidget(self.status, 1)
        top.addWidget(whatsthis.help_button(COMMAND, self.form))
        lay.addLayout(top)
        self.view = QtWidgets.QTextBrowser()
        self.view.setOpenExternalLinks(True)
        lay.addWidget(self.view, 1)
        self.input = QtWidgets.QPlainTextEdit()
        self.input.setPlaceholderText("Pregunta a Claude sobre este proyecto. Ej.: «¿qué me falta para "
                                      "terminar el garaje?» o «¿por qué el tramo T3 da aviso?». "
                                      "Ctrl+Intro envía.")
        self.input.setMaximumHeight(90)
        lay.addWidget(self.input)
        row = QtWidgets.QHBoxLayout()
        self.send_btn = QtWidgets.QPushButton("Enviar")
        self.send_btn.setDefault(True)
        self.send_btn.clicked.connect(self.send)
        new_btn = QtWidgets.QPushButton("Nueva conversación")
        new_btn.clicked.connect(self.reset)
        key_btn = QtWidgets.QPushButton("Clave…")
        key_btn.setToolTip("Clave de la API de Claude (se guarda solo en este equipo)")
        key_btn.clicked.connect(lambda: (ask_key(self.form), self.refresh_status()))
        row.addWidget(self.send_btn)
        row.addWidget(new_btn)
        row.addWidget(key_btn)
        lay.addLayout(row)
        self.mcp = QtWidgets.QCheckBox("Conectar con Claude Desktop / Claude Code")
        self.mcp.setToolTip("Deja que Claude Desktop o Claude Code usen las herramientas de RedAire sobre el "
                            "documento abierto. FreeCAD pide permiso antes de cambiar nada.")
        self.mcp.toggled.connect(self.toggle_bridge)
        lay.addWidget(self.mcp)
        from .qt import QtGui
        shortcut = getattr(QtGui, "QShortcut", None) or getattr(QtWidgets, "QShortcut", None)
        if shortcut is not None:                         # Ctrl+Intro envía (Qt5: QtWidgets; Qt6: QtGui)
            shortcut(QtGui.QKeySequence("Ctrl+Return"), self.input).activated.connect(self.send)
        self.conv = None
        self.busy = False
        self.reset()

    # -- conversación
    def reset(self):
        """Empieza una conversación nueva (Claude olvida lo hablado)."""
        self.conv = core.Conversation(call=self._call, run_tool=run_tool)
        self.view.clear()
        self.add("claude", "Hola. Soy Claude, el asistente de RedAire. Miro tu proyecto, te digo qué paso toca y "
                           "qué botón pulsar, y te explico resultados y avisos. Antes de cambiar nada te "
                           "preguntaré. ¿En qué te ayudo?")
        self.refresh_status()

    def _call(self, messages):
        client = getattr(self, "_client", None)
        if client is None:
            raise RuntimeError("Sin conexión con Claude.")
        return core.make_caller(client, model())(messages)

    def refresh_status(self):
        sdk = load_sdk() is not None
        key = bool(api_key() or os.environ.get("ANTHROPIC_API_KEY"))
        parts = [f"Modelo: {model()}"]
        parts.append("clave puesta" if key else ("sin clave (pulsa «Clave…»)" if sdk else
                                                 "falta la biblioteca «anthropic» (se instala al enviar)"))
        if bridge_running():
            parts.append("Claude Desktop conectado")
        self.status.setText(" · ".join(parts))

    def add(self, who, text):
        """Añade un mensaje al chat."""
        colors = {"tecnico": "#1f4e79", "claude": "#222", "tool": "#777", "error": "#a00"}
        names = {"tecnico": "Tú", "claude": "Claude", "tool": "", "error": "Aviso"}
        body = html.escape(text).replace("\n", "<br>")
        if who == "tool":
            self.view.append(f'<p style="color:{colors[who]};font-size:small">⚙ {body}</p>')
        else:
            self.view.append(f'<p style="color:{colors[who]}"><b>{names[who]}:</b> {body}</p>')
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())

    def on_event(self, ev):
        if ev.kind == "texto":
            self.add("claude", ev.text)
        elif ev.kind == "herramienta":
            self.add("tool", f"Claude usa «{ev.tool}» {ev.text}".strip())
        elif ev.kind == "error":
            self.add("error", ev.text)
        elif ev.kind == "fin":
            self.busy = False
            self.send_btn.setEnabled(True)
            self.send_btn.setText("Enviar")

    def _ready(self) -> bool:
        """Biblioteca y clave a punto (las pide si faltan)."""
        if load_sdk() is None and not install_sdk(self.form):
            self.add("error", "Sin la biblioteca «anthropic» no puedo hablar con Claude.")
            return False
        if not (api_key() or os.environ.get("ANTHROPIC_API_KEY")):
            ask_key(self.form)
        self._client = make_client()
        self.refresh_status()
        if self._client is None:
            self.add("error", "No he podido conectar con Claude: revisa la clave («Clave…»).")
            return False
        return True

    def send(self):
        """Envía la pregunta del técnico."""
        text = self.input.toPlainText().strip()
        if not text or self.busy:
            return
        if not self._ready():
            return
        _ensure_timer()
        self.input.clear()
        self.add("tecnico", text)
        self.busy = True
        self.send_btn.setEnabled(False)
        self.send_btn.setText("Pensando…")
        _Worker(self, text).start()

    # -- Claude Desktop
    def toggle_bridge(self, on):
        if not on:
            stop_bridge()
            self.add("tool", "Claude Desktop desconectado.")
            self.refresh_status()
            return
        port = start_bridge()
        self.add("tool", f"FreeCAD escucha a Claude Desktop en 127.0.0.1:{port} (solo este equipo).")
        path = desktop_config_path()
        has = False
        try:
            with open(path, encoding="utf-8") as f:
                has = "redaire" in (json.load(f).get("mcpServers") or {})
        except (OSError, ValueError):
            pass
        if not has:
            r = QtWidgets.QMessageBox.question(
                self.form, "RedAire · Claude Desktop",
                "Para que Claude Desktop vea RedAire hay que añadirlo a su configuración:\n"
                f"{path}\n\n(Se guarda una copia .bak de la que haya.) ¿Lo añado?\n\n"
                "Para Claude Code, la línea es:\n" + claude_code_command())
            if r == QtWidgets.QMessageBox.Yes:
                try:
                    p = write_desktop_config(path)
                    self.add("tool", f"Añadido a {p}. Cierra y abre Claude Desktop para que lo vea.")
                except Exception as e:
                    self.add("error", f"No he podido escribir {path}: {e}")
        self.refresh_status()


def start():
    """Abre (o trae delante) el panel del asistente."""
    global _DOCK
    _ensure_timer()
    if _DOCK is None:
        mw = Gui.getMainWindow()
        panel = AssistantPanel()
        dock = QtWidgets.QDockWidget("RedAire · Asistente Claude", mw)
        dock.setObjectName("RedAireAsistenteClaude")
        dock.setWidget(panel.form)
        mw.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock)
        _DOCK = (dock, panel)
    dock, panel = _DOCK
    panel.refresh_status()
    dock.show()
    dock.raise_()
    panel.input.setFocus()
    return panel
