# Cómo contribuir

RedIFC (RedAire y RedAgua) necesita dos perfiles por igual:

- **Programadores** (Python, FreeCAD, Qt).
- **Ingenieros e instaladores de climatización**: validan reglas de cálculo, transcriben tablas
  y catálogos, preparan casos de prueba y revisan resultados. No hace falta programar.

Antes de nada lee [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) y
[`docs/reglas-calculo.md`](docs/reglas-calculo.md). Si eres una IA, además [`AGENTS.md`](AGENTS.md).

## Flujo de trabajo

1. **Todo empieza en una Issue** (plantillas: tarea, error, validación de ingeniería).
2. Rama desde `main`: `tipo/descripcion` (p. ej. `feat/piezas-3d`, `fix/te-retorno`).
3. Commits pequeños y explicados.
4. **Pull Request** contra `main` enlazando la Issue (`Closes #NN`), con la plantilla rellena.
5. Si cambia algún resultado de cálculo: etiqueta `needs-engineering-review` y revisión de un
   ingeniero, con el antes y el después.

Con GitHub Desktop: *Current branch → New branch*, haz los cambios, *Commit*, *Push* y
*Create Pull Request*.

## Definición de «hecho»

- [ ] Criterio de aceptación de la Issue cumplido y demostrable.
- [ ] Pruebas automáticas (caso normal, límites y errores): `python -m pytest -q` en verde.
- [ ] Si es de cálculo: valores esperados **calculados a mano** con su fuente, en el test o en
      `docs/casos-validacion/`.
- [ ] Docstring en cada función nueva y comentarios donde la lógica no sea evidente.
- [ ] Datos con fuente: norma, tabla y edición, o catálogo y página. Lo que no tenga fuente,
      marcado PENDIENTE / HIPÓTESIS / VERIFICAR ([ADR-0003](docs/adr/0003-nunca-un-cero-silencioso.md)).
- [ ] Documentación actualizada (`docs/`, `HELP.md`, ADR si cambia una decisión).
- [ ] Entrada en `CHANGELOG.md`.
- [ ] Probado dentro de FreeCAD si toca la interfaz.

## Entorno

```
git clone https://github.com/juancar75/redaire-freecad.git
cd redaire-freecad
pip install pytest PySide6
python -m pytest -q
python -m redaire examples/oficina.json --csv oficina.csv --bc3 oficina.bc3
```

Para probar dentro de FreeCAD, clona (o enlaza) la carpeta en `<carpeta de usuario>/Mod/RedAire`.

## Publicar una versión

Sube `__version__` (`redaire/__init__.py`) y `<version>` (`package.xml`), anota `CHANGELOG.md`
y haz push a `main`. La acción *Instalador Windows* crea la release con el `.exe`
([ADR-0004](docs/adr/0004-publicacion-y-actualizacion.md)).

## Datos

Nunca subas proyectos reales de clientes ni PDF de normas o catálogos: solo datos sintéticos y
las tablas transcritas con su fuente.
