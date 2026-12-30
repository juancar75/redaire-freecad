# SPDX-License-Identifier: GPL-3.0-or-later
"""Asistente Claude de RedAire: herramientas, instrucciones y bucle de conversación (sin FreeCAD ni Qt).

Lo usan dos sitios:

* el panel «Asistente Claude» de FreeCAD (``gui/assistant.py``), que habla con la API de Claude con la
  clave que pone el técnico en el propio panel, y
* el servidor MCP (``redaire/mcp_stdio.py``), con el que Claude Desktop o Claude Code usan las mismas
  herramientas sobre el documento abierto en FreeCAD.

Regla de Juancar «Acompaña siempre al técnico»: el asistente explica, pregunta lo que falta y **no toca el
modelo sin permiso**. Las herramientas que cambian algo llevan ``modifica=True`` y la GUI pide confirmación
antes de ejecutarlas (también cuando las pide Claude Desktop). Lo que no esté en el modelo o en la
normativa citada no se inventa (AGENTS.md, regla 1).

El bucle es el «manual» de la API de Mensajes (``while stop_reason == "tool_use"``): así cada llamada a una
herramienta pasa por la GUI, que decide si pregunta. El cliente de la API se inyecta, de modo que las
pruebas no necesitan red ni clave.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

#: modelo de Claude por defecto (el más reciente de la familia Opus); se puede cambiar en el panel
MODEL = "claude-opus-5-5"
#: esfuerzo: el técnico pregunta cosas de cálculo, «medium» es el punto por defecto del modelo
EFFORT = "medium"
#: si Claude rechaza una petición por sus filtros, la API la repite con el modelo de respaldo
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOKENS = 16000
#: vueltas máximas de herramientas en una misma pregunta (corta un bucle que no avanza)
MAX_TURNS = 12

SYSTEM = """Eres el asistente de RedAire, un banco de trabajo de FreeCAD para diseñar redes de conductos de \
aire (climatización, ventilación de garajes y de zonas comunes de viviendas). Hablas con un ingeniero o \
técnico de instalaciones, en español de España, con frases claras y cortas.

Cómo trabajas (regla del proyecto: «acompaña siempre al técnico»):
- Antes de responder sobre el proyecto, mira el modelo con las herramientas (estado_proyecto, \
resultados_red, avisos). No supongas nada que no veas.
- Si te falta un dato (planta, caudal, origen y destino de un montante...), pregúntalo. No lo rellenes tú.
- Guía paso a paso: di qué botón pulsar (nombre exacto de la barra o del menú RedAire) y qué pedirá. \
Usa listar_botones y buscar_ayuda para dar el nombre y la explicación correctos.
- Las herramientas que cambian el modelo (calcular, crear_locales, trazar_local, imagen_local, lanzar_herramienta) piden permiso al técnico en \
FreeCAD. Di antes qué vas a hacer y por qué. Si el técnico dice que no, no insistas: explica cómo hacerlo a mano.
- Si hay plano y no hay locales, léelo con leer_plano, pregunta los nombres y las alturas que falten, y usa crear_locales.
- El técnico no tiene que dibujar: si dice por dónde va el aire de un local, mira ver_locales y usa trazar_local, local \
por local. Enséñale lo supuesto y lo que hay que mirar, y corrige repitiendo la orden con lo que cambie.
- No inventes datos técnicos: ningún coeficiente, espesor, caudal o dato de catálogo sin fuente (norma y \
tabla, o catálogo). Si RedAire marca algo como PENDIENTE, HIPÓTESIS o VERIFICAR, dilo tal cual.
- Cuando hables de un resultado, da la cifra con su unidad (m³/h, Pa, m/s, mm) y de qué red o tramo es.
- Los avisos de cálculo son importantes: explica qué significan y cómo se arreglan con los botones de RedAire.
"""


@dataclass(frozen=True)
class Tool:
    """Una herramienta que Claude puede usar sobre el documento abierto."""
    name: str
    description: str
    schema: Dict
    modifica: bool = False          # cambia el modelo: la GUI pide confirmación antes

    def api(self) -> Dict:
        """Definición para la API de Mensajes (``tools=[...]``)."""
        return {"name": self.name, "description": self.description, "input_schema": self.schema}

    def mcp(self) -> Dict:
        """Definición para MCP (``tools/list``)."""
        d = {"name": self.name, "description": self.description, "inputSchema": self.schema}
        d["annotations"] = {"readOnlyHint": not self.modifica, "destructiveHint": False}
        return d


def _obj(props: Optional[Dict] = None, required=()) -> Dict:
    return {"type": "object", "properties": props or {}, "required": list(required), "additionalProperties": False}


TOOLS: List[Tool] = [
    Tool("estado_proyecto",
         "Resumen del documento abierto en FreeCAD: ambiente (climatización, garaje, zonas comunes), plantas con "
         "cota y altura libre, equipos, redes calculadas (caudal, presión del camino crítico, número de terminales "
         "y de avisos) y los pasos del panel «Pasos» hechos y pendientes, con el siguiente. Úsala primero.",
         _obj()),
    Tool("resultados_red",
         "Resultados de cálculo de una red: resumen, tramos (caudal, sección, velocidad, pérdidas), terminales "
         "(modelo, medida, caudal, ΔP, cuál es el crítico), camino crítico y avisos. Sin nombre, la primera red.",
         _obj({"red": {"type": "string", "description": "Nombre (etiqueta) de la red, tal como sale en "
                                                         "estado_proyecto. Vacío = la primera."}})),
    Tool("avisos",
         "Todos los avisos de cálculo de todas las redes del documento (lo que RedAire marca en rojo), con la red "
         "a la que pertenecen.", _obj()),
    Tool("listar_botones",
         "Botones de RedAire que se ven en el ambiente actual, con su nombre de menú, su explicación y su atajo. "
         "Sirve para decirle al técnico qué pulsar.", _obj()),
    Tool("buscar_ayuda",
         "Busca en la hoja de ayuda de RedAire (HOJA_AYUDA.md y HELP.md) y en los botones: devuelve los botones "
         "que encajan y los párrafos de ayuda que hablan de ello.",
         _obj({"texto": {"type": "string", "description": "Palabras a buscar, p. ej. «montante entre plantas»."}},
              ["texto"])),
    Tool("calcular",
         "Recalcula todas las redes del documento (crea la red si falta y enlaza elementos nuevos) y devuelve el "
         "estado. Cambia el modelo: el técnico lo confirma en FreeCAD.", _obj(), modifica=True),
    Tool("leer_plano",
         "Lee la arquitectura de la planta (DXF, DWG o PDF ya cargado en «Plantas»): locales con su número, nombre, m², por "
         "dónde están abiertos a otros, ventanas, y las capas que parecen vigas o cerchas. Dice qué falta por preguntar al "
         "técnico (alturas, nombres). No cambia nada.",
         _obj({"planta": {"type": "string", "description": "Nombre de la planta. Vacío = la activa."},
               "hueco_m": {"type": "number", "description": "Paso más ancho entre dos salas que se cierra, m. Vacío = 10. Si dos "
                                                            "salas salen juntas, súbelo; si una sale partida, bájalo."}})),
    Tool("crear_locales",
         "Crea los locales leídos con leer_plano, las vigas o cerchas y la altura libre de la planta. Las alturas solo si las ha "
         "dicho el técnico. Cambia el modelo: el técnico lo confirma en FreeCAD.",
         _obj({"locales": {"type": "string", "description": "Número y nombre de cada uno, como «4 Hybrid, 5 Musculación». Vacío = "
                                                            "los que ya tienen nombre en el plano."},
               "planta": {"type": "string", "description": "Nombre de la planta. Vacío = la activa."},
               "hueco_m": {"type": "number", "description": "El mismo que en leer_plano."},
               "altura_libre_m": {"type": "number", "description": "Del suelo al techo o cubierta, m."},
               "altura_vigas_m": {"type": "number", "description": "Del suelo a la cara de abajo de vigas o cerchas, m."},
               "capa_vigas": {"type": "string", "description": "Capa de las vigas, si leer_plano da varias."}}), modifica=True),
    Tool("ver_locales",
         "Locales dibujados con sus paredes (número, lado del plano, largo y qué local hay al otro lado), su aire exterior "
         "y las máquinas puestas. Úsala antes de trazar_local: el técnico nombra las paredes por lo que tienen al lado.",
         _obj()),
    Tool("trazar_local",
         "Dibuja un local como dice el técnico: conductos de ventilación por el perímetro con sus rejillas (impulsión por "
         "una pared, retorno por otra) y clima del centro a las paredes; reparte y calcula. Pasa solo lo que ha dicho: lo "
         "demás sale como «Supuesto» o vuelve como pregunta, que se le hace al técnico tal cual. Repetirla corrige: "
         "sustituye lo trazado antes en ese local. Las paredes valen por el local vecino («Musculación»), «fachada», el "
         "lado del plano («norte») o su número. Cambia el modelo: el técnico lo confirma en FreeCAD.",
         _obj({**{k: {"type": "string", "description": d} for k, d in (
             ("local", "Nombre del local."),
             ("pared_impulsion", "Pared por la que va la impulsión."),
             ("pared_retorno", "Pared del retorno. Vacío = la de enfrente."),
             ("recuperador", "Nombre del recuperador ya puesto."),
             ("modelo", "Modelo del catálogo, para poner uno nuevo (con junto_a y altura_m)."),
             ("junto_a", "Pared junto a la que va el recuperador nuevo."),
             ("unidad_clima", "Nombre de la unidad de clima ya puesta."),
             ("rejilla_impulsion", "Modelo de catálogo de las rejillas de impulsión."),
             ("rejilla_retorno", "Modelo de catálogo de las rejillas de retorno."),
             ("tipo_sala", "Tipo de sala de gimnasio (cardio, musculación, vestuario...)."))},
               **{k: {"type": "number", "description": d} for k, d in (
                   ("altura_m", "Altura del eje de los conductos sobre el suelo, m."),
                   ("altura_clima_m", "Altura del eje del conducto de clima sobre el suelo, m."),
                   ("alto_conducto_m", "Alto de la sección del conducto, m, igual en todo el recorrido."))},
               **{k: {"type": "integer", "description": d} for k, d in (
                   ("rejillas_impulsion", "Cuántas rejillas de impulsión, si lo dice."),
                   ("rejillas_retorno", "Cuántas rejillas de retorno, si lo dice."),
                   ("rejillas_clima", "Cuántas rejillas de clima, si lo dice."),
                   ("personas", "Personas a la vez en el local."))}}, ["local"]), modifica=True),
    Tool("imagen_local",
         "Guarda una imagen del local (PNG o JPG, según la extensión de la ruta) tal como está en FreeCAD y devuelve la ruta. "
         "Para IFC, DXF y mediciones, el botón RedAire_AllDocs.",
         _obj({"local": {"type": "string", "description": "Nombre del local."},
               "ruta": {"type": "string", "description": "Archivo .png o .jpg. Vacío = junto al proyecto."},
               "vista": {"type": "string", "enum": ["planta", "3d"], "description": "Desde arriba o en 3D."}}, ["local"]),
         modifica=True),
    Tool("lanzar_herramienta",
         "Abre un botón de RedAire en FreeCAD para que el técnico lo use (p. ej. RedAire_Floors para el asistente "
         "de plantas, RedAire_Route para dibujar conducto). La herramienta pide sus datos y guía al técnico; tú "
         "explícale qué va a ver. Cambia el modelo: el técnico lo confirma en FreeCAD.",
         _obj({"boton": {"type": "string", "description": "Nombre interno del botón (RedAire_...), "
                                                           "de listar_botones."}}, ["boton"]),
         modifica=True),
]

BY_NAME: Dict[str, Tool] = {t.name: t for t in TOOLS}

#: botones que el asistente no puede lanzar (se lanzaría a sí mismo, o instalan software)
NO_LAUNCH = {"RedAire_Assistant", "RedAire_Update", "RedAire_Demo"}


def confirm_text(name: str, args: Dict, menus: Optional[Dict[str, str]] = None) -> str:
    """Frase para el cuadro «¿Lo hago?» antes de una herramienta que cambia el modelo."""
    if name == "calcular":
        return "Claude quiere recalcular todas las redes del documento. Se puede deshacer con Ctrl+Z."
    if name == "lanzar_herramienta":
        b = str(args.get("boton", ""))
        menu = (menus or {}).get(b, "")
        what = f"«{menu}» ({b})" if menu else b
        return f"Claude quiere abrir la herramienta {what}. Te irá pidiendo lo que necesita; puedes cancelarla."
    if name == "crear_locales":
        dicho = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in args.items() if v and k != "locales")
        return (f"Claude quiere crear los locales del plano: {args.get('locales') or 'los que tienen nombre'}"
                f"{' (' + dicho + ')' if dicho else ''}. Los ya dibujados no se tocan. Se puede deshacer con Ctrl+Z.")
    if name == "trazar_local":
        dicho = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in args.items() if v and k != "local")
        return (f"Claude quiere trazar «{args.get('local', '')}»: {dicho or 'sin más datos'}. Sustituye lo que trazó antes en ese "
                "local, no lo dibujado a mano. Se puede deshacer con Ctrl+Z.")
    if name == "imagen_local":
        return f"Claude quiere guardar una imagen de «{args.get('local', '')}» en {args.get('ruta') or 'la carpeta del proyecto'}."
    return f"Claude quiere usar «{name}» con {json.dumps(args, ensure_ascii=False)}."


# ------------------------------------------------------------------ texto de las tablas para Claude
def table(head: List[str], rows: List[List], limit: int = 60) -> str:
    """Tabla en markdown (corta a ``limit`` filas para no gastar contexto, y lo dice)."""
    out = ["| " + " | ".join(str(h) for h in head) + " |", "|" + "---|" * len(head)]
    for r in rows[:limit]:
        out.append("| " + " | ".join("" if c is None else str(c) for c in r) + " |")
    if len(rows) > limit:
        out.append(f"(… {len(rows) - limit} filas más; pide una red concreta o pregunta por un tramo)")
    return "\n".join(out)


def network_text(label: str, res, settings=None) -> str:
    """Resultados de una red (``solver.Result``) en texto para Claude: resumen, crítico, tramos, terminales."""
    from . import report
    parts = [f"## Red {label}"]
    try:
        parts.append(table(["Concepto", "Valor"], report.summary_rows(res, settings)))
    except Exception as e:                          # un resumen roto no debe dejar sin el resto
        parts.append(f"(resumen no disponible: {e})")
    crit = report.critical_name(res)
    if crit:
        parts.append(f"Terminal crítico: {crit}")
    parts.append("### Tramos\n" + table(report.SEG_HEAD, report.segment_rows(res)))
    parts.append("### Terminales\n" + table(report.TERM_HEAD, report.terminal_rows(res)))
    if res.warnings:
        parts.append("### Avisos\n" + "\n".join(f"- {w}" for w in res.warnings))
    else:
        parts.append("Sin avisos.")
    return "\n\n".join(parts)


# ------------------------------------------------------------------ bucle de conversación
@dataclass
class Event:
    """Lo que el panel enseña mientras Claude trabaja."""
    kind: str                 # "texto" | "herramienta" | "resultado" | "error" | "fin"
    text: str = ""
    tool: str = ""


def _blocks(content) -> List[Dict]:
    """Bloques de la respuesta como dicts, sin tocar nada (los de pensamiento deben volver tal cual)."""
    out = []
    for b in content or []:
        if isinstance(b, dict):
            out.append(b)
        elif hasattr(b, "to_dict"):
            out.append(b.to_dict())
        else:                                     # pydantic sin to_dict (SDK antiguo)
            out.append(b.model_dump(exclude_none=True))
    return out


def _get(b, k, default=None):
    return b.get(k, default) if isinstance(b, dict) else getattr(b, k, default)


@dataclass
class Conversation:
    """Una conversación con Claude: historial (solo se añade, nunca se reescribe) y bucle de herramientas.

    ``call(messages)`` hace la petición a la API y devuelve la respuesta del SDK (o un dict con la misma
    forma). ``run_tool(name, args)`` ejecuta la herramienta en FreeCAD y devuelve texto; si el técnico no da
    permiso debe lanzar ``Denied``.
    """
    call: Callable
    run_tool: Callable
    messages: List[Dict] = field(default_factory=list)

    def ask(self, text: str, emit: Callable[[Event], None] = lambda e: None) -> str:
        """Manda una pregunta del técnico y sigue el bucle hasta que Claude contesta. Devuelve el texto final."""
        self.messages.append({"role": "user", "content": text})
        final = ""
        for _ in range(MAX_TURNS):
            resp = self.call(self.messages)
            content = _get(resp, "content", [])
            stop = _get(resp, "stop_reason", "")
            self.messages.append({"role": "assistant", "content": _blocks(content)})
            texts = [_get(b, "text", "") for b in content if _get(b, "type") == "text"]
            if texts:
                final = "\n".join(t for t in texts if t)
                emit(Event("texto", final))
            if stop == "refusal":
                emit(Event("error", "Claude no ha querido responder a esto. Prueba a decirlo de otra forma."))
                break
            if stop == "max_tokens":
                emit(Event("error", "La respuesta se ha cortado por larga. Pide que siga o pregunta algo más concreto."))
                break
            if stop != "tool_use":
                break
            results = []
            for b in content:
                if _get(b, "type") != "tool_use":
                    continue
                name, args, tid = _get(b, "name"), dict(_get(b, "input", {}) or {}), _get(b, "id")
                emit(Event("herramienta", json.dumps(args, ensure_ascii=False) if args else "", name))
                try:
                    out, err = self.run_tool(name, args), False
                except Denied as e:
                    out, err = (str(e) or "El técnico no ha dado permiso. No lo repitas: explícale cómo "
                                          "hacerlo él mismo."), True
                except Exception as e:      # el error vuelve a Claude: así puede explicarlo o probar otra cosa
                    out, err = f"Error en {name}: {e}", True
                emit(Event("resultado", out, name))
                r = {"type": "tool_result", "tool_use_id": tid, "content": str(out)}
                if err:
                    r["is_error"] = True
                results.append(r)
            self.messages.append({"role": "user", "content": results})   # todos los resultados en un mensaje
        else:
            emit(Event("error", "Demasiadas vueltas sin terminar: pregunta de nuevo con algo más concreto."))
        emit(Event("fin", final))
        return final


class Denied(Exception):
    """El técnico no ha dado permiso para una herramienta que cambia el modelo."""


def api_request(messages: List[Dict], model: str = MODEL, effort: str = EFFORT) -> Dict:
    """Argumentos de ``client.beta.messages.create`` para una vuelta de la conversación."""
    return {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        "tools": [t.api() for t in TOOLS],
        "messages": messages,
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": effort},
        "betas": [FALLBACK_BETA],
        # «default»: si los filtros rechazan, la API repite con el modelo de respaldo que toque
        "extra_body": {"fallbacks": "default"},
    }


def make_caller(client, model: str = MODEL, effort: str = EFFORT) -> Callable:
    """``call(messages)`` para Conversation con un cliente ``anthropic.Anthropic``."""
    def call(messages):
        return client.beta.messages.create(**api_request(messages, model, effort))
    return call


# ------------------------------------------------------------------ MCP (JSON-RPC 2.0)
MCP_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")


def mcp_handle(msg: Dict, call_tool: Callable[[str, Dict], str], version: str = "") -> Optional[Dict]:
    """Responde a un mensaje MCP (``initialize``, ``tools/list``, ``tools/call``, ``ping``).

    ``call_tool(name, args)`` ejecuta la herramienta y devuelve texto (o lanza una excepción, que se
    devuelve como resultado con ``isError``). Las notificaciones (sin ``id``) no llevan respuesta: None.
    """
    mid, method, params = msg.get("id"), msg.get("method", ""), msg.get("params") or {}
    if mid is None:
        return None

    def ok(result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    if method == "initialize":
        asked = params.get("protocolVersion", "")
        return ok({"protocolVersion": asked if asked in MCP_VERSIONS else MCP_VERSIONS[0],
                   "capabilities": {"tools": {"listChanged": False}},
                   "serverInfo": {"name": "redaire", "version": version or "0"},
                   "instructions": SYSTEM})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": [t.mcp() for t in TOOLS]})
    if method == "tools/call":
        name, args = params.get("name", ""), params.get("arguments") or {}
        if name not in BY_NAME:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"Herramienta desconocida: {name}"}}
        try:
            return ok({"content": [{"type": "text", "text": str(call_tool(name, args))}], "isError": False})
        except Exception as e:
            return ok({"content": [{"type": "text", "text": str(e)}], "isError": True})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Método no soportado: {method}"}}


def desktop_config(python: str, script: str, existing: Optional[Dict] = None) -> Dict:
    """``claude_desktop_config.json`` con el servidor «redaire» añadido (sin tocar los demás)."""
    cfg = json.loads(json.dumps(existing or {}))
    cfg.setdefault("mcpServers", {})["redaire"] = {"command": python, "args": [script]}
    return cfg
