# RedIFC — redes de instalaciones en FreeCAD

Complemento para **FreeCAD 1.x** con dos bancos de trabajo sobre el mismo proyecto y los mismos planos. Cada banco
tiene sus ambientes, con sus normas y sus herramientas:

| Banco | Para qué | Ambientes | Estado |
|---|---|---|---|
| **RedAire** | Conductos de aire | Garajes (nuevo y as-built), oficinas, gimnasios, colegios, residencias, viviendas y zonas comunes | En uso |
| **RedAgua** | Tuberías de agua | Suelo radiante, con bomba de calor y fancoils; clima, fontanería y PCI | Suelo radiante, en pruebas; el resto, en preparación |

Los dos se instalan y se actualizan juntos. Lo dibujado en un banco se ve en el otro, pero solo se modifica desde el suyo.

# RedAire: conductos de aire

Banco de trabajo que traza, dimensiona y calcula redes de conductos de
impulsión o extracción, en la línea de EasyDuct: dibujas el eje de la red, colocas el
ventilador y los terminales con su caudal, y obtienes secciones, pérdidas de carga, camino
crítico, punto de trabajo del ventilador y mediciones.

> Estado: **MVP 0.1**. El motor de cálculo tiene tests; la interfaz está probada con un FreeCAD
> simulado y falta probarla en FreeCAD real.

## Qué hace

- **Red desde líneas**: usa líneas o polilíneas de Draft, Sketch o Part como eje. Une los
  extremos con tolerancia y parte los tramos en las T dibujadas sin cortar.
- **Formas**: circular (serie UNE-EN 1506), rectangular (lados UNE-EN 1505, con altura fija
  opcional y relación de aspecto máxima) y oval plano (tubo de Ø aplanado a un eje menor, con el
  perímetro conservado).
- **Dimensionado**: por pérdida de carga constante (Pa/m) con velocidad máxima, o solo por
  velocidad máxima. Distingue la velocidad del tronco de la de los ramales finales.
- **Fricción**: Darcy-Weisbach con Colebrook-White. En conductos no circulares usa el diámetro
  equivalente (Huebscher en rectangular, Heyt-Díaz en oval) y su velocidad equivalente, el mismo
  criterio que la herramienta AIRTUB. Los accesorios usan la velocidad real.
- **Piezas especiales automáticas**: codos (por ángulo), reducciones y derivaciones (paso recto o
  ramal), detectadas a partir de la geometría.
- **Coeficientes SMACNA** (*HVAC Systems Duct Design*, 3ª ed. 1990, cap. 14, comprobados sobre la
  imagen de cada tabla):
  - codo circular de gajos 14-10B (nº de gajos y R/D según la velocidad, IG C-7) y factor de
    ángulo 14-10A; codo rectangular de radio 14-10F con R/W = 1,0 y corrección por Reynolds;
  - te o injerto circular 14-14A (ramal según Qb/Qc, Ab/Ac y ángulo 30/45/60/90°; paso recto
    según Vs/Vc); te rectangular 14-14Q;
  - contracción 14-12A (ángulo supuesto 30°, configurable).
  Las derivaciones van referidas a la presión dinámica de ENTRADA, como dice la edición 1990 (el
  borrador de 2006 que circula dice lo contrario y tiene intercambiadas las tablas de 30° y 90°).
  Oval: tablas circulares, marcado como HIPÓTESIS. Casilla sin dato: PENDIENTE. Valor limitado al
  borde de la tabla: FUERA DE RANGO (el cálculo sale NO VALIDADO).
- **Camino crítico**: ΔP hasta cada terminal, terminal crítico y exceso a regular en el resto.
- **Ventilador**: presión requerida (red + pérdidas internas del equipo) y punto de trabajo, si
  le das la curva.
- **Mediciones**: m de conducto por sección, m² de chapa (perímetro × longitud por el eje, sin
  descontar piezas), espesor y kg, y número de piezas especiales y terminales.
- **Fabricación (SMACNA, con fuente en cada tramo)**: espesor de chapa según la clase de presión
  (*HVAC DCS* 3ª ed. 2005: rectangular sin refuerzo 2-47M; circular 3-5M en sobrepresión y
  3-10M a 3-13M en depresión; oval 3-15M), redondeado al espesor comercial superior. Los tramos que la tabla no cubre salen **REQUIERE REFUERZO** o **VERIFICAR**,
  sin espesor inventado. También: codos de gajos con R/D y número de piezas según la velocidad
  (Tabla C-7), clase de sellado (Tabla C-1), cuelgues de conducto circular (Tabla C-10, o tu
  separación si es más estricta) y número de tubos de largo comercial (3 m por defecto).
  Codos de gajos, sellado y cuelgues: SMACNA *HVAC Duct Systems Inspection Guide*, 2ª ed. (2000).
- **Estanquidad UNE-EN 1507 (rectangular) y UNE-EN 12237 (circular)**: clase A/B/C/D,
  comprobación de la presión de diseño contra la presión estática límite (rectangular: clase de
  presión 1, 2 o 3 en positivo y 200/500/750 Pa en depresión; circular: A ±500, B +1000/-750,
  C y D +2000/-750 Pa; oval asimilado a circular como HIPÓTESIS), aviso si el ventilador necesita más presión que la de diseño y
  fuga máxima admisible de la red (f_máx = k·p^0,65·10⁻³ m³/s·m²) en m³/h y % del caudal. La
  normas no fijan espesores; por eso los espesores siguen saliendo de SMACNA DCS 2005.
- **Terminales de catálogo**: cada terminal puede ser "manual" (pérdida que metes tú) o de un
  catálogo de `redaire/catalogs/` (JSON ampliable). Con medida fija calcula ΔP, LwA, alcance y
  velocidad efectiva interpolando la tabla del fabricante (ΔP en ley potencial, LwA en log Q); sin
  medida, elige la menor que cumple el LwA máximo. Fuera de tabla: EXTRAPOLADO (no validado) o
  PENDIENTE. Incluidos: KOOLAIR 20-SH y 20-DH (impulsión, simple y doble deflexión), 21-SVC y 21-DVC (para conducto circular, con comprobación de altura de rejilla frente a Ø de conducto), y de retorno 20-45-H (lamas fijas a 45°), 22-5 y 22-5-I (retícula recta e inclinada); difusores rotacionales DF-RO (ficha DFRO con plénum: Ø de conexión y separación B entre difusores), DF-RA y DF-RQ (preselección de la Serie 40.2); persiana de toma o expulsión 210-TA (ΔP por velocidad frontal leída de los gráficos del catálogo, curva toma o expulsión según el tipo de red).
- **Tipo de red**: impulsión, retorno o extracción. Fija el signo de la presión y las velocidades
  de partida (impulsión 6/4 m/s, retorno 4/3 m/s, extracción 5/4 m/s en tronco/ramal final).
- **Medición UNE 100716:2012 (rectangular)**: por piezas, con las fórmulas de la norma
  (recto, codo y reducción 2(A+B)·(L+UT); bifurcación con L2 = codo de 90°), UT según la unión
  (vaina 0,024 / perfil integral 20: 0,120 / perfil 30: 0,170) y mínimo de 1 m² por pieza. Lo que
  la norma no fija se marca como HIPÓTESIS y es configurable: L del codo por el radio exterior
  (R/W = 1), L1 de la bifurcación, largo de reducciones y largo máximo de pieza recta (1,5 m).
- **Medición UNE 100717:2013 (circular y oval)**: en metros lineales por diámetro (en oval, la boca
  de mayor perímetro): tubo recto (partido en tubos de largo comercial, 3 m), codo por su
  desarrollo exterior, reducción, te simple L1 + L2 + Ø/2 y cruz L1 + L2 + L3 + Ø, con mínimo de
  1 ml por pieza. HIPÓTESIS configurables: R/D del codo (SMACNA C-7), cuerpo de la te
  (Ø ramal + 0,10 m), injerto (0,10 m) y reducción (0,30 m).
- **Salida**: tablas en un panel de FreeCAD, conductos en 3D y exportación a CSV (separador `;`,
  abre directo en Excel).

## Criterio: nunca un 0 silencioso

Cada pieza especial lleva su **fuente**. Si falta un coeficiente, la pieza queda **PENDIENTE** y
la red sale **CÁLCULO INCOMPLETO**. Si algún coeficiente se ha limitado al borde de su tabla, o se
usa la librería genérica (marcada *VERIFICAR*), sale **COMPLETO, NO VALIDADO**. Solo sale
**VALIDADO** cuando todas las piezas tienen coeficiente SMACNA dentro de tabla y todas las
secciones cumplen los límites.

## Instalación

**Windows (recomendado):** descarga `Instalar_RedIFC.exe` de la última
[release](https://github.com/juancar75/redifc/releases/latest), ejecútalo y pulsa
*Instalar*. Detecta la carpeta de usuario de FreeCAD (1.0 y 1.1+), guarda copia de la versión
anterior y avisa si no encuentra FreeCAD. Abre FreeCAD y elige **RedAire Conductos** o **RedAgua**.

Manual:

1. En FreeCAD, abre la consola de Python (*Ver → Paneles → Consola de Python*) y ejecuta
   `App.getUserAppDataDir()`. Te da tu carpeta de usuario; dentro está (o crea) `Mod`.
2. Clona el repo dentro de esa carpeta `Mod`:
   ```
   cd <carpeta de usuario>/Mod
   git clone https://github.com/juancar75/redifc.git RedAire
   ```
   (o descarga el ZIP del repositorio y descomprímelo como `Mod/RedAire`: la carpeta conserva ese nombre; así funciona
   *Buscar actualizaciones*).
3. Reinicia FreeCAD y elige **RedAire Conductos** en el selector de bancos de trabajo.

## Uso

1. **Dibuja la ruta** con *Línea* o *Polilínea* (barra *Dibujo*), con el enganche a extremos
   activado. Cotas en mm. Las T se pueden dibujar sin cortar la línea principal.
2. **Coloca rejillas**: pincha en la ruta (Ctrl+clic para varias), en un extremo o a mitad de
   tramo, pulsa *Colocar rejillas* y da el caudal. **Calcula solo**: crea la red con todas las
   líneas del documento y coloca el equipo en el único extremo libre sin rejilla.
3. **Resultados**: panel inferior (Resumen, Tramos, Piezas, Terminales, Mediciones, Piezas UNE)
   y conductos en 3D. *Exportar CSV…* para Excel y **Mediciones BC3…** para Presto (conductos
   según UNE 100716/100717, rejillas y cuelgues, sin precios).

Opcional:
- *Colocar ventilador* si hay varios extremos libres o para meter curva y pérdidas internas.
- Doble clic en *RedConductos* para los criterios (tipo de red, forma, método, Pa/m,
  velocidades, altura fija, material, clases, cuelgues).
- *Crear red de conductos* con líneas seleccionadas para tener varios circuitos en el mismo
  documento. Cada red lleva **tipo** (impulsión, retorno, extracción, admisión, expulsión),
  **planta** y **nombre de circuito**: las mediciones BC3 salen desglosadas por circuito.

Las piezas especiales se generan solas en cada cálculo (como EasyDuct).

**Recuperadores**: *RedAire → Recuperador de calor* enlaza las cuatro redes y comprueba los dos
ventiladores con las curvas de Luymar UR-EC, ARFIT ECOEVO 3 o S&P CAD-COMPACT.

**Ventiladores de catálogo** (garajes, extracción, desenfumado): en el ventilador de la red,
*Catalogo* S&P CVHT (calcula rpm) o S&P CHGT (calcula ángulo de álabe y motor).

Para probar sin dibujar nada: menú **RedAire → Ejemplo: oficina**. Ayuda completa en
**RedAire → Ayuda y versión** ([HELP.md](HELP.md)).

## Actualizar

**RedAire → Buscar actualizaciones** compara la versión instalada con la publicada en GitHub
(rama `main`) y, si hay una nueva, la descarga e instala (guarda antes una copia en
`<carpeta de usuario>/RedAire_copias`). Al activar el banco avisa en la consola si hay versión
nueva. No hace falta token (el repositorio es público). Solo si volviera a ser privado pediría
una vez un token de GitHub de solo lectura (fine-grained, `redifc`, *Contents: Read-only*).

Si lo instalaste con `git clone`, actualiza con `git pull` o GitHub Desktop.

Publicar una versión: sube `__version__` en `redaire/__init__.py` y `<version>` en
`package.xml`, anota los cambios en `CHANGELOG.md` y haz push a `main`.

## Sin FreeCAD (motor y línea de comandos)

```
python -m redaire examples/oficina.json --csv resultados.csv
python -m pytest            # tests (los de la GUI necesitan PySide6)
```

## Configuración propia

Medidas normalizadas, rugosidades, coeficientes de accesorios y la tabla de espesores de chapa
están en `redaire/core/data.py`. Para cambiarlos sin tocar el código, crea
`redaire_config.json` en tu carpeta de usuario de FreeCAD (la del paso 1). Solo hace falta poner
lo que cambia; ver `examples/redaire_config.ejemplo.json`.

## Documentación

| Documento | Para qué |
|---|---|
| [HELP.md](HELP.md) | Manual de uso (también en FreeCAD: *Ayuda y versión*) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Cómo está hecho: módulos, flujo, convenciones, cómo ampliarlo |
| [docs/reglas-calculo.md](docs/reglas-calculo.md) | Reglas técnicas con sus fuentes (SMACNA, UNE, catálogos) |
| [docs/casos-validacion/](docs/casos-validacion/) | Casos calculados a mano |
| [docs/adr/](docs/adr/) | Decisiones de diseño y por qué |
| [docs/backlog.md](docs/backlog.md) | Pendiente, con prioridades |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Cómo colaborar (personas) |
| [AGENTS.md](AGENTS.md) | Reglas para agentes de IA |
| [CHANGELOG.md](CHANGELOG.md) | Cambios por versión |

## Estructura

```
InitGui.py, Init.py, package.xml   banco de trabajo (FreeCAD lo carga al arrancar)
redaire/core/      motor de cálculo en Python puro (sin FreeCAD): modelo, secciones, fricción,
                   dimensionado, piezas SMACNA, espesores, medición UNE, estanquidad,
                   terminales, solver, informes, CSV, BC3, JSON
redaire/catalogs/  catálogos de rejillas y difusores (JSON con su fuente)
redaire/gui/       objetos paramétricos, comandos, paneles, ayuda y actualización
redaire/updater.py comprobación e instalación de versiones desde GitHub
installer/         instalador para Windows (Instalar_RedIFC.exe)
tests/             pruebas del motor, de la GUI (FreeCAD simulado) y del instalador
examples/          red de ejemplo y configuración de ejemplo
docs/              arquitectura, reglas de cálculo, ADR, casos de validación, backlog
```

El pendiente está en [docs/backlog.md](docs/backlog.md).

## Licencia

GPL-3.0-or-later ([LICENSE](LICENSE)).
