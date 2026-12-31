# Arquitectura de RedIFC (RedAire y RedAgua)

> Estado: **v0.4** (MVP en uso). Cada decisión de peso tiene su ADR en [`docs/adr/`](adr/).
> Las reglas técnicas de cálculo, con sus fuentes, están en [`reglas-calculo.md`](reglas-calculo.md).

## 0. Nombres

**RedIFC** es el conjunto: lo que se instala y se actualiza. Dentro van dos bancos de FreeCAD, **RedAire** y **RedAgua**
(**RedGas** está escrito pero apartado: `redgas.VISIBLE`), y cada uno tiene sus ambientes. Los nombres internos no cambiaron con el conjunto: la carpeta `Mod/RedAire`,
los paquetes `redaire`/`redagua`/`redgas`, las preferencias `Mod/RedAire`, `RedAire_copias`, los comandos `RedAire_*`, las
propiedades y `Document.Meta` se guardan en instalaciones y proyectos. Tampoco cambia la dirección de `core/ifcguid.py`,
de la que salen los GlobalId del IFC.

## 1. Objetivo y alcance

Banco de trabajo de **FreeCAD** para diseñar redes de conductos de aire con el flujo de
EasyDuct: se dibuja la ruta, se colocan rejillas y el programa dimensiona, calcula pérdidas,
genera las piezas especiales, mide la chapa según UNE y exporta mediciones a **BC3** (Presto).

Requisitos que condicionan el diseño:

| Requisito | Consecuencia |
|---|---|
| Nunca un dato inventado | Lo que no sale de tabla, norma o catálogo queda **PENDIENTE**, **HIPÓTESIS** o **VERIFICAR**, visible en tablas y en el estado del cálculo ([ADR-0003](adr/0003-nunca-un-cero-silencioso.md)) |
| Trazabilidad | Cada K, espesor, ΔP de terminal y medición lleva su **fuente** (tabla y edición) en una columna |
| Uso por ingenieros sin programar | Todo desde la interfaz de FreeCAD; instalador `.exe` y actualización desde el menú |
| Mantenible por personas e IA | Motor puro Python sin FreeCAD, probado en milisegundos; docstrings en todo; ver [`AGENTS.md`](../AGENTS.md) |

## 2. Vista de módulos

```
  Ingeniero ──▶ FreeCAD (Dibujar conducto o Draft: dibuja la ruta)
                   │
        ┌──────────▼───────────────────────────────────────────┐
        │ redaire/gui  (depende de FreeCAD y Qt)                │
        │  commands.py   botones y menú → auto_calculate        │
        │  route_tool.py trazado con el ratón (eventos, panel)  │
        │  guide_panel.py panel «Pasos» (modo guiado)           │
        │  objects.py    objetos paramétricos: Red, Terminal,   │
        │                Ventilador, Pérdida; build_network()   │
        │  panels.py     panel de criterios y dock de resultados│
        │  help.py       ayuda, versión, actualizar             │
        └──────────┬───────────────────────────────────────────┘
                   │ core.Network  (geometría + criterios, sin FreeCAD)
        ┌──────────▼───────────────────────────────────────────┐
        │ redaire/core  (Python puro, determinista)             │
        │  model.py      Network, Node, Segment, Terminal...    │
        │  guide.py      pasos y frases del modo guiado         │
        │  solver.py     solve(): árbol → caudales → medidas →  │
        │                piezas → presiones → crítico → UNE     │
        │  sizing / section / friction      dimensionado        │
        │  smacna_fittings / fittings       K de piezas         │
        │  fabrication                      espesores, cuelgues │
        │  terminals + catalogs/*.json      rejillas KOOLAIR    │
        │  measure_une / une_en1507         medición y estanq.  │
        │  equipment + catalogs/equipos     recuperadores       │
        │  route                            trazado interactivo │
        │  connect / series                 conexión y reparto  │
        │  dxf                              plantillas DXF      │
        │  dwg / pdf_vec / ifc_plan         planos DWG, PDF, IFC│
        │  geom3d / termgeo / ports         plan 3D y puertos   │
        │  bim                              elementos IFC       │
        │  report / report_html / bc3       tablas, informe, BC3│
        │  tarifa + catalogs/tarifas        precios PVP         │
        └──────────────────────────────────────────────────────┘
  redaire/ifc_post.py  sistemas con sus totales de cálculo, tipos, plantas, puertos, aislamientos (IfcRelCoversBldgElements) y datos estándar en el IFC (sin FreeCAD)
  docs/ids/redaire.ids requisitos IDS 1.0 del IFC (se comprueban en las pruebas y en la CI)
  redaire/gui/bim.py   componentes BIM de FreeCAD y exportación IFC
  redaire/updater.py   versión publicada en GitHub (sin FreeCAD)
  redaire/core/assistant.py  asistente Claude: herramientas, instrucciones, bucle y MCP (sin FreeCAD)
  redaire/gui/assistant.py   panel «Asistente Claude», permiso antes de cambiar y puente MCP (127.0.0.1)
  redaire/mcp_stdio.py       servidor MCP stdio para Claude Desktop / Claude Code (reenvía al FreeCAD abierto)
  installer/           Instalar_RedIFC.exe (PyInstaller, GitHub Actions)
```

**Regla de dependencias:** `core` no importa nada de FreeCAD ni de Qt. Todo lo que se pueda
calcular se calcula en `core` y se prueba con `pytest` sin FreeCAD. `gui` solo traduce
entre el documento de FreeCAD y `core`.

## 3. Flujo de un cálculo

1. El usuario dibuja líneas (Draft) y coloca rejillas con **Colocar rejillas**.
2. `commands.auto_calculate()` crea la `RedConductos` si no existe (con `LineasAuto`),
   enlaza líneas y elementos (`sync_network`) y pide `recompute()` al documento.
3. FreeCAD llama a `DuctNetwork.execute()` → `build_network()` construye un `core.Network`:
   - aristas rectas de las líneas → tramos (se parten en las T y donde hay rejillas o pérdidas);
   - terminales, ventilador (o el único extremo libre), pérdidas adicionales, medidas fijas.
4. `core.solve(net, cfg)` devuelve un `Result` (ver docstring de `solve` para los 6 pasos).
5. `execute()` guarda `(net, res)` en `objects.RESULTS`, rellena las propiedades de estado y
   dibuja los conductos 3D. `panels.show_results()` pinta las pestañas.
6. Exportar: informe HTML (`report_html.html_report`, camino crítico primero), CSV (`report.write_csv`) y BC3 (`bc3.write_bc3`), valorado con la tarifa de
   `tarifa.py` (`catalogs/tarifas/*.json`) a PVP con el descuento como factor.

Los resultados **no se guardan** en el `.FCStd`: se regeneran al recalcular. Lo que se guarda
son las propiedades (criterios, caudales, medidas fijas), que son la entrada.

## 4. Convenciones

| Tema | Convención |
|---|---|
| Unidades | Geometría en **mm** (como FreeCAD); longitudes de cálculo en m; caudal m³/h; presión Pa; velocidad m/s |
| Signo de presión | `Settings.signed_pressure`: + impulsión, − retorno/extracción (entra en espesores y estanquidad) |
| Velocidades | Fricción con el **diámetro equivalente** y su V_eq; piezas y límites con la **velocidad real** Q/A |
| K de piezas | Siempre referidos a la **velocidad de salida** y cargados en el tramo de salida |
| Ids | Nudos `N1..`, tramos `T1..`, terminales `R1..`, piezas `A1..`, pérdidas `P1..` (por orden de creación) |
| Estados | `CÁLCULO VALIDADO` / `CÁLCULO COMPLETO, NO VALIDADO` / `CÁLCULO INCOMPLETO` (ver `Result.validated`) |
| Textos de fuente | Empiezan por la norma o tabla; `PENDIENTE`, `VERIFICAR`, `HIPÓTESIS`, `FUERA DE RANGO`, `EXTRAPOLADO` son palabras clave que el estado detecta |
| Idioma | Código, comentarios, interfaz y documentación en español |
| Licencia | GPL-3.0-or-later, cabecera SPDX en cada `.py` ([ADR-0006](adr/0006-licencia.md)) |

## 5. Cómo se amplía

| Quiero… | Dónde |
|---|---|
| Un recuperador (o equipo de dos ventiladores) | `redaire/catalogs/equipos/<familia>.json` con `sides`, `models` y `curves` (Pa disponibles por filtración), fuente y forma de lectura; prueba que compare con algún dato tabulado del catálogo |
| Un catálogo de rejillas/difusores | `redaire/catalogs/<modelo>.json` (copiar uno parecido; `terminals.py` los carga solos) + prueba en `tests/test_core.py` |
| Una tabla SMACNA nueva | `smacna_fittings.py` (transcribir literal, con la tabla en un comentario) y su rama en `SmacnaLibrary.k` |
| Un criterio de medición UNE | `measure_une.py` (marcar HIPÓTESIS lo que la norma no fije; valor en `data.DEFAULTS`) |
| Un valor por defecto | `data.DEFAULTS`; el usuario lo puede sobrescribir con `redaire_config.json` |
| Un botón | clase `Cmd...` en `commands.py`, registrarla en `COMMANDS` y añadirla en `InitGui.py` |
| Una columna de resultados | `report.py` (cabecera y filas) — la GUI y el CSV la toman solas |
| Una exportación | módulo en `core/` (puro) + botón en `panels.py` / `commands.py` |

## 6. Pruebas

- `tests/test_core.py`: motor (dimensionado, SMACNA, espesores, UNE, catálogos, BC3...).
- `tests/test_gui_smoke.py`: cableado de la interfaz con un FreeCAD simulado
  (`tests/fake_freecad/`) y Qt sin pantalla. **No sustituye** a probar dentro de FreeCAD.
- `tests/test_auto_update.py`: flujo ruta + rejillas, actualizador e instalador.
- `tests/test_geom3d.py`: plan 3D (recortes, radios, ejes) sin FreeCAD.
- `tests/freecad_real/check_geometry.py`: la CI lo ejecuta con **FreeCAD real** (conda-forge) y
  comprueba los sólidos con OpenCascade; publica imagen y STEP en la pre-release `geometria-ci`.
- Caso de referencia calculado a mano: [`casos-validacion/oficina.md`](casos-validacion/oficina.md).

`python -m pytest -q` debe quedar en verde antes de cada push (la CI lo repite en Linux y Windows).

## 7. Publicación

Subir la versión en `redaire/__init__.py` y `package.xml`, anotar `CHANGELOG.md` y hacer push a
`main`. La acción *Instalador Windows* compila `Instalar_RedIFC.exe` y crea la release; los
usuarios la reciben con *Buscar actualizaciones* ([ADR-0004](adr/0004-publicacion-y-actualizacion.md)).
