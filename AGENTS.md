# Instrucciones para agentes de IA (Claude, Copilot, Codex...)

Lee esto antes de tocar el repositorio. Vale también para personas que se incorporan.

## Qué es

**RedIFC**: complemento de FreeCAD con dos bancos, **RedAire** (conductos de aire, tipo EasyDuct) y **RedAgua** (en
preparación); **RedGas** está apartado (`redgas.VISIBLE`). Cada uno, con sus ambientes. RedIFC es solo el nombre del conjunto (`redaire.CONJUNTO`):
no renombres carpetas, paquetes, propiedades ni preferencias `RedAire`, que se guardan en instalaciones y proyectos. Mapa del código:
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Reglas técnicas y fuentes:
[`docs/reglas-calculo.md`](docs/reglas-calculo.md). Decisiones: [`docs/adr/`](docs/adr/).
Pendiente: [`docs/backlog.md`](docs/backlog.md).

## Reglas que no se negocian

1. **No inventes datos técnicos.** Ningún coeficiente, espesor, medida o dato de catálogo sin
   fuente (norma + tabla + edición, o catálogo + página). Si falta, `PENDIENTE`; si es un
   criterio propio, `HIPÓTESIS` o `VERIFICAR`, configurable en `data.DEFAULTS`. Nunca un 0
   silencioso ([ADR-0003](docs/adr/0003-nunca-un-cero-silencioso.md)).
2. **`redaire/core` no importa FreeCAD ni Qt.** Lo calculable va en `core`, con pruebas.
3. **Cambiar un resultado de cálculo** exige: fuente citada, ejemplo resuelto a mano, test
   actualizado y avisar en la PR (etiqueta `needs-engineering-review`).
4. **SMACNA**: se usa la edición 1990 de *Duct Design*; no copies del borrador de 2006
   ([ADR-0002](docs/adr/0002-smacna-1990.md)).
5. **Presupuestos**: el BC3 va sin precios; los precios se ponen en Presto a PVP con el
   descuento visible, nunca a neto ([ADR-0005](docs/adr/0005-bc3-sin-precios.md)).
6. Todo en **español**: código, comentarios, interfaz, documentación y commits.
7. Sin datos de clientes reales en el repositorio, tests ni Issues.

## Cómo trabajar

- Antes de cambiar: `python -m pytest -q` (debe estar en verde) y lee el docstring del módulo.
- Cada función con docstring; comentarios donde la lógica no sea evidente; cabecera SPDX.
- Tras cambiar: pruebas nuevas, `python -m pyflakes redaire installer`, `CHANGELOG.md`.
- La interfaz se prueba con un FreeCAD simulado (`tests/fake_freecad/`): si tocas la GUI,
  di en la PR que falta probarlo en FreeCAD real.
- Publicar = subir la versión en `package.xml` y `redaire/__init__.py` + push a `main`.

## Mapa rápido

| Quiero cambiar… | Fichero |
|---|---|
| Cómo se dimensiona | `redaire/core/sizing.py`, `section.py` |
| Pérdidas por fricción | `redaire/core/friction.py` |
| K de piezas especiales | `redaire/core/smacna_fittings.py` |
| Espesores, cuelgues, sellado | `redaire/core/fabrication.py` |
| Medición UNE | `redaire/core/measure_une.py` |
| Recuperadores (dos ventiladores, cuatro redes) | `redaire/core/equipment.py`, `redaire/catalogs/equipos/*.json` |
| Rejillas y difusores | `redaire/catalogs/*.json`, `redaire/core/terminals.py` |
| Orden del cálculo | `redaire/core/solver.py` (`solve`) |
| Tablas, CSV, BC3 | `redaire/core/report.py`, `redaire/core/bc3.py` |
| Botones y menú | `redaire/gui/commands.py`, `InitGui.py` |
| Objetos y propiedades de FreeCAD | `redaire/gui/objects.py` |
| Paneles | `redaire/gui/panels.py` |
| BIM e IFC | `redaire/core/bim.py`, `redaire/gui/bim.py`, `redaire/ifc_post.py` |
| Geometría 3D | `redaire/core/geom3d.py`, `objects.element_solids` |
| Asistente Claude y MCP | `redaire/core/assistant.py`, `redaire/gui/assistant.py`, `redaire/mcp_stdio.py` |
| Ayuda y actualización | `HELP.md`, `redaire/gui/help.py`, `redaire/updater.py` |
| Bancos RedAgua y RedGas | `redagua/`, `redgas/`, `redaire/core/bancos.py`, `redaire/gui/bancos.py` |
| Instalador | `installer/instalar_redaire.py`, `.github/workflows/instalador.yml` |
