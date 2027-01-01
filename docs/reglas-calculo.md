# Reglas de cálculo de RedAire

> Estado: **en uso, pendiente de revisión técnica externa**. Cualquier cambio en estas reglas
> requiere la etiqueta `needs-engineering-review`, citar la fuente y actualizar la prueba
> indicada en cada apartado. Valores por defecto en `redaire/core/data.py` (`DEFAULTS`).

Principio general ([ADR-0003](adr/0003-nunca-un-cero-silencioso.md)): **ningún valor se
inventa**. Si una tabla no da dato, el resultado es `PENDIENTE` y el cálculo queda
INCOMPLETO; si se usa un valor límite de tabla, `FUERA DE RANGO`; si se extrapola un
catálogo, `EXTRAPOLADO`; lo que decide RedAire sin norma, `HIPÓTESIS` o `VERIFICAR`.

## 1. Topología y caudales

- La red debe ser un **árbol** con raíz en el ventilador. Un anillo es error.
- Las líneas se parten donde otra línea termina en su interior (T sin cortar) y donde hay una
  rejilla o una pérdida adicional a mitad de tramo. Tolerancia de enganche: 5 mm.
- Si no hay ventilador, el equipo se coloca en el **único** extremo libre sin rejilla
  (si hay varios, error: hay que colocarlo).
- Caudal de un tramo = suma de los terminales aguas abajo. Prueba: `test_route_grilles_calculate`.

## 2. Dimensionado (`sizing.py`)

- Medidas: circular UNE-EN 1506 (80…1250 mm); rectangular UNE-EN 1505, lados de 100 a 2000 mm
  en pasos de 50 mm, con altura fija opcional y relación de aspecto ≤ 4; oval plano derivado
  del circular con el eje menor dado.
- Candidatos ordenados de menor a mayor perímetro (chapa). Se elige el **primero** que cumple:
  - velocidad real ≤ v máx (tronco: tramos con más de un terminal aguas abajo; ramal: uno);
  - método *fricción*: además R ≤ fricción objetivo (Pa/m).
- Velocidades por defecto por tipo de red: impulsión 6/4, retorno 4/3, extracción 5/4 m/s
  (tronco/ramal, criterio HVACDUCT4); admisión 4/3 y expulsión 5/4 m/s (criterio propio de
  partida, VERIFICAR).
- Signo de la presión de diseño: + en impulsión y expulsión; − en retorno, extracción y admisión.
- Si ninguna medida cumple: la mayor, con `Cumple = NO` (el cálculo no se valida).
- Una medida fijada por el usuario (pestaña Tramos) no se redimensiona.

## 3. Fricción (`friction.py`)

- Darcy-Weisbach con factor de Colebrook-White (iterado desde Swamee-Jain); laminar 64/Re.
- Aire seco a 101 325 Pa: ρ = p/(287,05·T), viscosidad de Sutherland. A 20 °C: ρ = 1,204 kg/m³.
- No circulares: **diámetro equivalente** (rectangular Huebscher De = 1,30(ab)^0,625/(a+b)^0,25;
  oval Heyt-Diaz De = 1,55·A^0,625/P^0,25) y velocidad ficticia V_eq = Q/(π·De²/4) solo
  para la fricción (SMACNA §5.9.4, mismo criterio que AIRTUB).
- Rugosidades (mm, VERIFICAR con fabricante): galvanizado 0,09; inoxidable 0,05; panel de lana
  de vidrio 0,9; flexible 3,0; PVC 0,03.

## 3 bis. Circuitos al dibujar (`gui/objects.py`)

- Cada línea de eje guarda su circuito (`RedAireCircuito`). Las redes automáticas toman solo las
  líneas libres de su circuito (`SistemaLineas`); se crea una por circuito. Así impulsión y
  retorno no se unen aunque compartan un punto (criterio de EasyDuct: no se conectan rejillas de
  impulsión a un conducto de extracción). Líneas sin circuito (Draft o documentos antiguos): a la
  red automática sin circuito, que también toma las nuevas de su TipoRed.
- Los modelos que se ofrecen al colocar terminales se filtran por el `system` del catálogo:
  impulsión en impulsión/expulsión; retorno en retorno/extracción/admisión.
  Prueba: `test_supply_and_return_circuits_never_join`.

## 3 ter. Soportes (`fabrication.rect_hangers`, `fabrication.en12236_checks`)

- **Rectangular** (SMACNA DCS 2005): pares de soportes por semiperímetro P/2 y separación (tabla
  5-1M; la separación de la obra, *SeparacionCuelgues*, se lleva a la columna igual o mayor; 3 m
  máximo). Trapecio de largo W + 2·152 mm (5-3M nota b) con la carga de un vano: chapa + 4,89
  kg/m² de aislamiento (hipótesis de 5-1M) + carga adicional; perfil 5-3M más ligero que la
  admite y cumple la flecha de UNE-EN 12236; carril equivalente de 5-4M. P/2 > 4880 mm o trapecio
  > 3660 mm: análisis especial (aviso).
- **Circular**: SMACNA IG C-10 (como antes) con la carga del vano para las comprobaciones.
- **UNE-EN 12236:2003** (no da tablas de separación ni tamaños: cap. 6 y 9): anclaje ×3 (7.1),
  componentes verticales ×1,5 (7.2, se comparan con la carga admisible de un soporte de 5-1M),
  flecha del trapecio ≤ 0,4 % de la distancia entre varillas (7.2; viga biapoyada con las dos
  paredes del conducto como cargas puntuales, E = 200 000 MPa, Ix de 5-3M). La carga de una
  persona y otras cargas (6 c, e, f) no tienen valor en la norma: *CargaAdicionalSoporte* (kg por
  soporte, 0 = no se suma). Prueba: `tests/test_soportes.py`.

## 4. Piezas especiales (`smacna_fittings.py`)

Se generan solas en cada cálculo, como en EasyDuct:

| Situación en un nudo | Pieza | Tabla (SMACNA Duct Design, 1990) |
|---|---|---|
| Cambio de dirección ≥ 10° | codo | 14-10A circular de radio · 14-10B circular de gajos (gajos y R/D por IG C-7) · 14-10F rectangular de radio sin álabes, R/W = 1,0 |
| Cambio de sección | reducción | 14-12A, ángulo 30° (HIPÓTESIS configurable) |
| Varias salidas | derivación (paso recto y ramal) | 14-14A circular (ramal 30°–90°) · 14-14Q rectangular |
| Punto con Pa fijos del usuario | adicional | Pérdida fija del usuario |

- ΔP = K · ρ·v²/2 con la **velocidad real de salida**, cargada en el tramo de salida.
- Las derivaciones de SMACNA van referidas a la velocidad **aguas arriba** (tronco): se
  convierten a la de salida con K_salida = K_tronco·(v_tronco/v_salida)².
- Se usa la edición **1990 publicada**: el borrador de 2006 tiene intercambiadas las rejillas
  de 30° y 90° de la 14-14A y refiere a aguas abajo ([ADR-0002](adr/0002-smacna-1990.md)).
  Posible discrepancia en AIRTUB: pendiente de revisar (backlog).
- Casilla vacía de la tabla → PENDIENTE. Fuera de los ejes de la tabla → valor de borde y
  FUERA DE RANGO (no validado).
- La librería *genérico* (coeficientes de partida) marca todo como VERIFICAR.

**Retorno, extracción y admisión** (el aire va de los terminales al ventilador; la red se sigue
recorriendo desde el ventilador):

| Pieza del solver | En el sentido del aire | Tabla (1990) | Pv de referencia |
|---|---|---|---|
| derivación, ramal | unión convergente | 14-13B te 90° circular (ramal ≠ 90°: HIPÓTESIS) · 14-13A unión 45° circular · 14-13C ramal circular a tronco rectangular · 14-13D rectangular | tramo común (lado ventilador) |
| derivación, paso recto | unión convergente | 14-13B paso recto (también para C y D, lo dice la tabla) · 14-13A en uniones a 45° | tramo común |
| reducción (menor hacia el terminal) | ampliación | 14-11A cónica circular (por Re) · 14-11B piramidal rectangular, θ = ángulo configurado | sección pequeña (aguas arriba) |
| ampliación del solver | contracción | 14-12A | lado ventilador |
| codo | codo | 14-10 (igual que en impulsión) | — |

- Las C negativas de las uniones convergentes (el ramal arrastra al tronco) se usan tal cual.
- 14-13C/D solo están para Ab/As = 0,5, As/Ac = 1, Ab/Ac = 0,5; con otra relación → HIPÓTESIS.
  14-13B paso recto es para As = Ac; con otra relación → HIPÓTESIS.
- Copiados tal cual del libro, con nota: 14-13A paso recto Vs/Vc 1,0, Ab/Ac 0,4 = 0,10;
  14-11A Re 2·10⁵, A1/A 6, 45° = 0,90.

Pruebas: `test_converging_junction_coefficients`, `test_return_reduction_is_expansion`,
`test_return_network_uses_converging_and_checks_catalog`, `test_smacna_converging_tables_against_book`,
`test_round_tee_branch_hand_calc`, `test_round_gore_elbow_and_angle_factor`, `test_rect_elbow_with_reynolds`, `test_contraction_safe_side_and_expansion_pending`, `test_example_is_validated_with_smacna` y el caso [oficina](casos-validacion/oficina.md).

## 5. Fabricación (`fabrication.py`)

- Espesor nominal SMACNA *HVAC Duct Construction Standards* 2005: rectangular Tabla 2-47M
  (sin refuerzo; casilla vacía = REQUIERE REFUERZO), circular Tabla 3-5M (positiva) y
  3-10M a 3-13M (helicoidal en depresión, sin rigidizadores), oval Tabla 3-15M (positiva).
- Espesor adoptado: el nominal redondeado **hacia arriba** a la serie comercial
  0,5/0,6/0,7/0,8/1,0/1,2/1,5/2,0 mm (VERIFICAR con taller).
- Sellado: IG Tabla C-1 (A ≥ 1000 Pa, B ≥ 750, C ≥ 500). Cuelgues de circular: IG Tabla C-10
  (o la separación propia si es menor). Codos de gajos: IG Tabla C-7.
- Codos de gajos de ángulo distinto de 90° (C-7 da 2 gajos a 45°): la 14-10B solo tabula 3, 4 y 5
  gajos de 90°; se usa la columna del codo de 90° con el mismo ángulo por junta,
  n90 = 90/(θ/(n−1)) + 1, acotado a 3–5, y después el factor de ángulo. **HIPÓTESIS**, se indica en la fuente de la K.
- kg = m² de chapa × espesor × 7850 kg/m³.

## 6. Medición (`measure_une.py`)

- **Rectangular, UNE 100716:2012** (contrastada con el texto de la norma, 25/11/2026):
  S = 2(A+B)·(L+UT) en recto (3.2), codo (3.3) y reducción (3.6); bifurcación (3.9) como suma de
  tronco y ramal con L2 = desarrollo de un codo de 90°; **mínimo 1 m² por pieza** (3.1);
  UT: vaina 0,024, perfil integral 20 0,120 y 30 0,170 m («a determinar por cada fabricante»).
  El L del codo es el desarrollo por la **generatriz exterior** (figura 2). Boca de mayor
  perímetro en codo recto, codo reducción, reducción, zapato y desvío.
- **Transformación rectangular ↔ circular (3.13)**: S = (C+C)·2·L, C = mayor de A, B y Ø
  (mínimo 0,250 m); concéntrica (la que dibuja RedAire): L = 2,00 si H ≤ C/2 + 50 mm. Si H es
  mayor, la norma escribe «2,00 + (H1 − H)» sin definir H1: se toma el exceso de H sobre
  C/2 + 50 mm (**INTERPRETACIÓN, VERIFICAR**). Válida hasta Ø1250.
- **Ramal circular desde conducto rectangular** (p. ej. el de un difusor con plenum): **injerto
  plano**, UNE 100717 4.13: **1 ml** del Ø del ramal.
- **Tapas** en los extremos con rejilla de conducto (21-SVC/21-DVC): circular u oval 1 ml
  (UNE 100717 4.15); rectangular S = (A+B)·0,8, mínimo 1 m² (UNE 100716 3.14).
- **Circular y oval, UNE 100717:2013** (contrastada con el texto de la norma, 25/11/2026), en ml:
  tubo = L; codo = desarrollo por la generatriz exterior (4.3); reducción = L a la boca de mayor
  Ø (4.4); te simple, cónica y doble cónica L1+L2+Ø/2 (4.5–4.7); cruz L1+L2+L3+Ø (4.8–4.9);
  **mínimo 1 ml por pieza** y boca de mayor Ø (oval: mayor perímetro) (4.1). Transformación:
  UNE 100716 hasta Ø1250; por encima, ØE = (A+B+L+Ø)/3 con L ≥ 1 m (4.18).
- Lo que ninguna de las dos normas fija porque depende de la pieza fabricada (criterio RedAire,
  configurable): R/W o R/D del codo; largo de reducción y transformación 0,30 m; **pieza recta
  rectangular de taller según la unión** (vaina 1,25 · perfil 20 1,36 · perfil 30 1,31 m, de
  catálogos de fabricantes; ANFACA y la UNE no lo fijan; propiedad *LargoPiezaRect* de la red
  para el taller de la obra): el tramo se trocea en piezas enteras + **pieza de ajuste**, y un
  resto < 0,30 m se reparte con la anterior en dos iguales (`measure_une.rect_pieces`); lo que ocupa la bifurcación sobre el tronco; cuerpo de te = Ø ramal
  + 0,10 m; injerto 0,10 m; tubo comercial 3 m. El anexo B de la UNE 100717 (informativo) dibuja
  una te Ø300 con ramal Ø200 a 45° de cuerpo 650 mm e injerto 350 mm.
- Pruebas: `tests/test_une100716.py`, `tests/test_core.py`.

## 7. Estanquidad (`une_en1507.py`)

- UNE-EN 1507 Tabla 1 (rectangular): la presión de diseño debe caber en la clase elegida
  (A: +400/−200; B, C, D: +400/+1000/+2000 por clase de presión, −500/−750 Pa).
  Fuga máxima f = k·p^0,65·10⁻³ m³/(s·m²), k = 0,027/0,009/0,003/0,001.
- UNE-EN 12237 Tabla 2 (circular): A ±500; B +1000/−750; C y D +2000/−750 Pa. Oval asimilado
  a circular (HIPÓTESIS). Ninguna de las dos fija espesores.
- **UNE-EN 12237:2003 contrastada con la norma**: tabla 2 (A ±500, B +1000/−750, C y D
  +2000/−750 Pa; f_máx = k·p^0,65·10⁻³ con k 0,027 / 0,009 / 0,003 / 0,001). El Resumen da también
  la superficie mínima del **ensayo in situ** (7.1.1: ≥ 10 % de la red y, si es posible, ≥ 10 m²;
  7.2.1: presiones ± no menores que la de diseño, 5 min dentro de ±5 %).

## 8. Terminales (`terminals.py`, `catalogs/*.json`)

- Datos leídos de las fichas KOOLAIR (Series 20, 21-SVC/DVC, 22, 40.2, DF-RO, 210-TA).
- Entre puntos de la tabla: ΔP por ley potencial (interpolación log-log), LwA lineal en log Q,
  alcance y Vk lineales. Por debajo del primer punto: ΔP ∝ Q², marcado EXTRAPOLADO (no
  validado). Por encima del último: esa medida no vale.
- Selección automática: la medida más pequeña cuyo LwA ≤ LwA máx y, en rejillas para conducto
  circular, compatible con el Ø del conducto. Medida fija: se evalúa y se avisa si no encaja.
- Persianas 210-TA: velocidad frontal en el área libre Af = (L−0,014)(H−0,109) m², ΔP de la
  curva de toma o expulsión, v ≤ 2,5 m/s.

## 9. Camino crítico y ventilador

- ΔP de un terminal = acumulada hasta su nudo + ΔP propio. El crítico es el mayor.
- Presión del ventilador = crítico + pérdidas internas del equipo. Exceso a regular en cada
  terminal = crítico − su ΔP. Punto de trabajo: corte de la curva del ventilador con la de la
  red (cuadrática por el punto de diseño).

## 10. Estado del cálculo (`solver.Result`)

- INCOMPLETO: falta algún dato en el camino de algún terminal (PENDIENTE).
- COMPLETO, NO VALIDADO: hay medida que no cumple, coeficiente genérico o FUERA DE RANGO,
  terminal EXTRAPOLADO o con AVISO.
- VALIDADO: todo lo anterior limpio.

## 11. Mediciones BC3 (`bc3.py`)

- Capítulos: rectangular (m², partidas por material y espesor), circular/oval (ml, por material
  y medida), rejillas y difusores (ud, por modelo y medida), soportación (ud, por Ø y varilla).
- Una línea de medición por pieza UNE con su tramo en el comentario. Con varias redes, las
  partidas iguales se juntan y las líneas se **desglosan por circuito** (tipo, planta,
  nombre): línea de cabecera, piezas y subtotal parcial (tipo 1 FIEBDC-3). Prueba:
  `test_bc3_breakdown_by_circuit`.
- **Precios** ([ADR-0008](adr/0008-bc3-con-tarifa-de-fabricante.md), `tarifa.py`): con tarifa
  configurada (por defecto MetalAir 2026, descuento 0 %), la partida se descompone en el recurso
  del fabricante a **PVP** con **factor 1 − dto** en la línea ~D (visible y recalculable en
  Presto). Valora tubo helicoidal galvanizado (€/ml por Ø y espesor; el ml UNE 100717 a precio
  de tubo es criterio RedAire), compuertas de regulación circulares y la abrazadera del cuelgue.
  Sin interpolar; espesor no tarifado → inmediato superior con aviso. Las notas internas van en
  el texto del recurso, no en el de la partida (lo ve el cliente). Sin tarifa, mediciones sin
  precio ([ADR-0005](adr/0005-bc3-sin-precios.md)). Prueba: `tests/test_tarifa.py`.
- Formato Presto 8.8: FIEBDC-3/2002, ANSI, CRLF, códigos ≤ 12 caracteres.
  Prueba: `test_bc3_export`; validado además con el importador de `presupuestos-bc3`.

## 12. Recuperadores de calor (`equipment.py`, `catalogs/equipos/*.json`)

- Ventilador de impulsión: ΔP necesaria = ΔP crítica de **admisión** + ΔP crítica de **impulsión**.
  Ventilador de extracción: **retorno/extracción** + **expulsión**. Caudal: el de la red de salida
  (aviso si la de entrada difiere más de un 2 %).
- Presión disponible: curva del catálogo con la filtración elegida, interpolada linealmente; fuera
  del tramo dibujado no se extrapola (FUERA DE CURVA). Margen = disponible − necesaria.
- Modelo *auto*: el de menor caudal nominal que cumple los dos ventiladores.
- Avisos: desequilibrio impulsión/extracción > 10 % (criterio propio); expulsión > 1800 m³/h
  (0,5 m³/s): recuperación obligatoria según RITE IT 1.2.4.5.2. La eficiencia mínima de su tabla
  está **PENDIENTE** de cargar del texto consolidado del BOE.
- Catálogos y cómo se leyeron:

| Familia | Datos | Lectura | Validación |
|---|---|---|---|
| Luymar UR-EC (800–6500) | Gráfica SELECCIÓN F6 y F6+F8 | Digitalizada del raster (±10 Pa, ±2 %) | Comprobación visual; HIPÓTESIS: disponible ya descontado y extracción con F6 |
| ARFIT ECOEVO 3 (40–87) | Presión estática disponible por filtración (6 combinaciones) | Trazado vectorial del PDF (<1 %) | Rótulo del catálogo |
| S&P CAD-COMPACT (500–4500) | Curvas 4/6/8/10 V, impulsión F7 y F7+F9, extracción M5 | Trazado vectorial del PDF (<1 %) | A caudal nominal da ≈150 Pa como la tabla, salvo 3200 (116 Pa: discrepancia del catálogo, anotada) |

Pruebas: `test_recuperador_luymar_auto_and_fixed`, `test_recuperador_pending_and_imbalance`,
`test_sp_cad_compact_curves_match_nominal_table`, `test_recuperador_with_four_networks`.

## 13. Ventiladores de catálogo de una red (`equipment.check_fan`)

- ΔP necesaria = ΔP del camino crítico + pérdidas internas del equipo (las del ventilador colocado).
- **S&P CVHT** (transmisión): curvas por rpm leídas del PDF; a otras rpm, semejanza Q ∝ n,
  p ∝ n² desde la curva dibujada más cercana. Rpm de 50 en 50 hacia arriba (como el catálogo),
  dentro del rango de la tabla y del tramo dibujado. Potencia de motor: PENDIENTE (las líneas de
  potencia de la gráfica no están cargadas). Ejemplo del catálogo (3000 m³/h a 30 mmcda → 1300
  rpm): la curva leída da 290 Pa (−1,3 %) y RedAire elige 1350 rpm; no redondea a favor.
- **S&P CHGT** (helicoidales): una curva por ángulo de álabe; se elige el menor ángulo que cumple.
  Motor por ángulo de la tabla ErP. Validación: estática de la curva + presión dinámica de
  salida (Ø nominal) = presión total del punto ErP, mediana −0,6 Pa, 510 de 511 puntos en
  ±7 Pa (la excepción, CHGT/4-800-6 300ºC 24°, −29 Pa, va anotada en el modelo).
- Modelo *auto*: el más pequeño que cumple (diámetro en CHGT, caudal máximo en CVHT), con la
  temperatura de desenfumado exigida.

Pruebas: `test_cvht_catalog_example`, `test_chgt_against_erp_table_and_auto_angle`,
`test_catalog_fan_on_network`.

## 14. Geometría 3D de las piezas (`geom3d.py`)

- **Codo**: barrido de la sección por un arco de radio R en el eje. Circular y oval: R = (R/D de
  SMACNA IG C-7) × Ø (o eje en el plano del codo); rectangular: R = R/W (1,0) × lado en el plano
  del codo. Ocupa t = R·tan(θ/2) de cada tramo; si no cabe, se reduce R y se avisa.
- **Reducción/transición**: transición recta entre secciones, de `une100716.reduction_length`
  (0,30 m), la misma longitud que usa la medición UNE. Tras el codo si coinciden.
- **Derivación**: el tronco sigue recto; el ramal nace en la pared del tronco (se recorta media
  dimensión del tronco en su dirección).
- Secciones: en horizontal, ancho horizontal y alto vertical; los montantes heredan la sección
  del tramo contiguo girada por el codo (casa sin torsión).
- Validación con FreeCAD real en la CI (`tests/freecad_real/check_geometry.py`, conda-forge):
  todos los sólidos válidos, volumen de cada codo = área × R × θ (Pappus) con error < 1 %, la
  salida del codo coincide con el inicio del tramo siguiente (< 1 mm). La CI publica una imagen y
  un STEP del ejemplo en la pre-release `geometria-ci`.

## 14 bis. Geometría de los terminales (`termgeo.py`)

Solo dibujo: no entra en el cálculo ni en las mediciones (los terminales se miden por unidad).

| Tipo de catálogo | Montaje | Medidas de catálogo usadas |
|---|---|---|
| `rejilla`, toma exterior (210-TA) | cara en el extremo del conducto, normal = dirección del tubo | L×H |
| `rejilla para conducto circular` (21-SVC/21-DVC) | sobre el lateral del tubo, L a lo largo del eje, a 100 mm del final; marco curvado al Ø del tubo; tapa final con normal = eje del conducto | ficha «Dimensiones genéricas» (`geometria` del JSON): largo L+30 con pestañas de 25, cuerpo L−5, hueco L−20, ancho H−5, fondo 25 (SVC) / 43 (DVC, con segunda fila de lamas); se avisa si Ø queda fuera de `duct_range` |
| `difusor rotacional` (DF-RO/RA/RQ) | con su **plenum PDL-RE de catálogo**: si el conducto llega en horizontal, el extremo es la **boca lateral** (ØC) y el plenum queda detrás; si llega en vertical, conexión por arriba | guía KOOLAIR (`plenum` del JSON): A ancho, B largo, C boca, D alto, E placa; la boca se dibuja centrada en D (VERIFICAR: el plano no la acota) |
| manual sin medida | boca esquemática con la sección del propio conducto | ninguna (no se inventa medida) |

Representativo (constantes `REPR_*`): chapa 2 mm, bisel del marco de la rejilla de conducto 12 mm, marco de rejilla de pared 25 mm, fondo 30 mm, lamas cada 20 mm, placa 15 mm,
plénum 150 mm, máximo 36 ranuras dibujadas, cuello = ½ placa si el catálogo no da `neck`.
Pruebas: `tests/test_termgeo.py`, `tests/freecad_real/check_geometry.py`.

## 14 ter. Compuertas (`model.DAMPER_TYPES`, `geom3d.py`, `bim.py`, `bc3.py`)

Una *Pérdida de carga adicional* con **Tipo** de compuerta (regulación, motorizada,
cortafuegos, cortahumos, antirretorno):

- **Cálculo**: suma su ΔP (Pa) en el tramo que llega al punto, igual que la pérdida genérica.
  *Metodo* = catálogo: la ΔP la pone el usuario del catálogo del fabricante.
- **Compuertas de regulación y motorizadas**: *Metodo* puede ser **SMACNA HVAC Systems Duct
  Design 1990, Tabla 14-18** (C sobre la Pv del tramo de entrada, ΔP = C·Pv; ángulo 0° = abierta):

  | Método | Caso 14-18 | Conducto | Variables |
  |---|---|---|---|
  | mariposa | A (chapa fina, circular) / B (rectangular) | circular / rectangular | ángulo 0–60° |
  | mariposa perfil aerodinámico | G | rectangular | ángulo 0–60° |
  | lamas paralelas | E | rectangular | ángulo 0–80°, L/R = N·W/2(H+W) 0,3–1,5 |
  | lamas opuestas | F | rectangular | ángulo 0–80°, L/R |

  Interpolación lineal (bilineal en E/F); fuera de tabla se toma el extremo y la fuente dice
  FUERA DE RANGO. Abierta (0°) en lamas: C = 0,52 para cualquier L/R. Criterio: el eje de las
  lamas va según el **ancho** del conducto (W = ancho, H = alto). Sin nº de lamas, o en conducto
  oval/circular para lamas, la pieza queda **PENDIENTE**. Cortafuegos, cortahumos y antirretorno
  no están en la tabla: solo catálogo.
- **3D**: cuerpo con la sección del conducto, centrado en el punto, con el largo de catálogo
  (propiedad *Longitud*) o 200 mm **representativos** (`dibujo.compuerta_largo`); bridas y eje
  de lama dibujados con medidas representativas. Recorta los tramos de los dos lados.
  Si cae en un codo o una reducción no se dibuja y se avisa: hay que moverla a un tramo recto.
- **BIM/IFC**: `IfcDamper` con PredefinedType BALANCINGDAMPER, CONTROLDAMPER, FIREDAMPER,
  SMOKEDAMPER o BACKDRAFTDAMPER; Pset con tipo, sección, caudal, ΔP y origen del largo; puertos
  a/b enlazados con los tramos.
- **BC3**: capítulo RA6 *Compuertas*, en unidades, una partida por tipo y sección.
- **Medición de conducto**: la UNE se sigue midiendo por el eje sin descontar el largo de la
  compuerta (VERIFICAR con el criterio de la obra).
- Pruebas: `tests/test_dampers.py`.

## 14 quater. Conexión de terminales (`connect.py`)

- Conducto elegido: el **horizontal** más cercano en planta (a igualdad, el de cota más próxima);
  los montantes no se usan.
- Ramal: te en el pie de la perpendicular → tramo perpendicular → (tramo paralelo si la te se
  corrió) → bajada vertical. Te a no menos de **300 mm** de un extremo del tramo (`MIN_TEE`,
  criterio de dibujo); en tramos más cortos, en su centro.
- **Difusores con plenum de catálogo** (DF-RO/RA/RQ): el ramal llega en **horizontal a la boca
  lateral** del plenum, a D/2 sobre la cara y a B/2 + cuello del eje del difusor, mirando al
  conducto, con un tramo recto previo de max(1,5·C + 100; 300) mm (criterio de dibujo: que quepa
  el codo). La medida es la fija o la que elige el cálculo con el caudal y el LwA máximo. Si no hay
  sitio (difusor casi bajo el conducto) se conecta por arriba del plenum (a D) y se avisa.
- Resto de terminales: la bajada termina en la cara.
- **Cuello de rejillas de pared en red rectangular** (`solver._grille_necks`): el tramo final de
  ≤ 1 m (`GRILLE_NECK_MAX_M`) que acaba en una rejilla de catálogo de tipo `rejilla` se hace de la
  medida nominal L×H de la rejilla (ancho L, alto H), sin reducción. Criterio RedAire: la medida
  nominal se toma como la del cuello (VERIFICAR con la ficha). Avisa si la velocidad supera la
  máxima de ramal. Solo si el tramo sale **perpendicular** al conducto (en línea = frontal). Se
  mide como injerto recto desde la cara del tronco (criterio). Prueba: `test_grille_neck_takes_grille_size`.
- **Reglas de colocación de rejillas** (`solver._grille_fit`, criterio RedAire; ninguna norma fija
  dónde va una rejilla en el conducto). Solo rejillas de pared de catálogo sin medida fija:
  - Lateral: H ≤ alto del conducto − `GRILLE_SIDE_MARGIN_MM` (50 mm); la de menor capacidad que cumple.
  - Lateral con **medida fija** (a mano o por «Repartir caudal») que no cabe: el tramo donde va y el que sigue
    **suben de alto** a H con marco + 50 mm, redondeado al lado comercial siguiente (`solver._grille_raise`;
    Juancar, 2026-12-20). No si la red o el tramo tienen alto fijo (manda el técnico: queda el aviso).
    Ejemplo: 3 rejillas 20-45-H 950x100 (128 mm con marco) de 410 m³/h en extracción a 5/4 m/s: el último
    tramo pasa de 250x150 a 200x200 (128 + 50 = 178 → 200). Prueba: `test_tramo_sube_de_alto_para_que_quepa_la_rejilla`.
  - Frontal: la rejilla se adapta al conducto: entre las medidas que dan el caudal con LwA ≤ máx.
    y sin extrapolar, la de mayor área que cabe en la cara (en cualquier sentido; se dibuja girada).
    Si ninguna cabe: AVISO (no validado) y transformación medida como reducción UNE 100716 (3.6,
    L de fabricación de reducciones).
  - Catálogo y tipo de red: rejilla de impulsión en retorno/extracción/admisión, o de retorno
    en impulsión/expulsión → AVISO (no validado): la ΔP y el LwA de la tabla no corresponden.
  - Distancia a piezas (`solver._grille_clearance`, solo impulsión y expulsión): recto previo por eje ≥ k × lado mayor del
    conducto (k = `rejillas.dist_min_piezas`, 1,5) desde el codo, te, reducción o compuerta
    anterior. En la lateral cuenta el tramo del tronco donde está la te; en la frontal y en las
    21-SVC, el tramo que acaba en la rejilla. Es un aviso (no invalida). Prueba:
    `test_grille_min_distance_to_fittings`.
  - Si una regla cambia medidas, se recalcula en una copia de la red. Pruebas:
    `test_grille_rules_frontal_and_lateral`, `test_grille_frontal_no_fit_measures_transformation`.
- **Diámetro del ramal de un difusor con plenum**: los tramos que solo alimentan a ese difusor se
  hacen del Ø de la boca del plenum (C de la guía) redondeado al Ø comercial UNE-EN 1506 igual o
  mayor (159→160, 199→200, 249→250, 314→315), sin reducción en la boca, como se monta en obra.
  Se indica en *Tramos* («boca plenum») y en el IFC (`Origen_medida`); si con ese Ø se supera la
  velocidad máxima de ramal, se avisa. Los tramos con medida fijada por el usuario mandan. Terminal a la cota del
  conducto o por encima: sin bajada (se avisa).
- El cálculo parte el conducto en la te y pone codos y derivaciones como en cualquier red.
- Pruebas: `tests/test_connect.py`, `tests/test_gui_smoke.py`.

## 14 quinquies. UNE-EN 16798-3:2025 (`une_en16798.py`)

- **SFP** (9.5): P_SFP = P / q_v en W/(m³/s), P = potencia eléctrica absorbida. Categorías de la
  tabla 16 (SFP 0 ≤ 300, SFP 1 ≤ 500, SFP 2 ≤ 750, SFP 3 ≤ 1250, SFP 4 ≤ 2000, SFP 5 ≤ 3000,
  SFP 6 ≤ 4500, SFP 7 > 4500) y suplementos de la tabla 17 (filtro complementario +300, HEPA
  +1000, EPA +500, gas +300, recuperador H2 o superior +300) que desplazan los límites.
  - Con *PotenciaAbsorbida* (W, del catálogo) en el ventilador, el Resumen da la SFP y su categoría.
  - Con la potencia **nominal** del motor (tabla ErP) solo se da una **cota superior**.
- **Equilibrado de caudales** (9.4, tabla 15) del recuperador: AB 1 (extracción > 1,15 ·
  impulsión) … AB 3 (0,95–1,05) … AB 5 (< 0,85). Sustituye al criterio propio del 10 %.
- Anexo C (tomas y expulsiones): aberturas **sin protección** con riesgo de agua o polvo a ≤ 2 m/s;
  distancias entre tomas y expulsiones según la categoría del aire. No se aplica automáticamente:
  la 210-TA lleva lamas y malla (límite del fabricante, 2,5 m/s).
- La norma **no** fija velocidades en conductos: las de admisión y expulsión siguen siendo
  criterio propio (VERIFICAR).
- Pruebas: `tests/test_une_en16798.py`.

## 14 sexies. UNE-EN 1506:2007 y UNE-EN 13180 (`une_en1506.py`)

- **Diámetros**: serie de la tabla 1 de UNE-EN 1506 (recomendados y complementarios: 80, 100,
  125, 150, 160, 200, 250, 300, 315, 355, 400, 450, 500, 560, 630, 710, 800, 900, 1000, 1120,
  1250). Antes se usaba la serie R20 (90, 112, 140, 180, 224, 280), que **no** es de la norma.
- **Codos circulares**: radio de la tabla 3, R = D (100 mm hasta Ø100) por defecto
  (`fittings.round_elbow_radius`; alternativa "SMACNA C-7"). Gajos según SMACNA IG C-7. La K sale
  de SMACNA 14-10B con ese R/D.
- **Reducciones circulares**: cono de 5.4.5, l = (d1 − d2)/(2·tg(α/2)) con α = 30°
  (`fittings.contraction_angle`, 15°–60°), más los dos solapes de la tabla 2 (25 / 50 / 100 mm).
  Se usa en el dibujo y en la medición.
- **T**: la norma pide l1 > 0,5·d3 + r (r ≥ 10 mm): el cuerpo de RedAire (d3 + 0,10 m) cumple.
- **Flexibles (UNE-EN 13180)**: solo circulares de Ø63 a Ø630 (tabla 1); si no, aviso. La norma
  no trata pérdidas de carga: la rugosidad del flexible sigue siendo VERIFICAR con el fabricante.
- **Rectangular, UNE-EN 1505**: por defecto solo los pares de lados de su tabla 1 (lado mayor
  200…2000 con sus lados menores; p. ej. no existen 550 ni 350) (`rect_series` = "UNE-EN 1505";
  "paso 50" vuelve a la fabricación libre cada 50 mm). Codos rectangulares con radio interior
  ≥ 100 mm (figura 3): R al eje = max(R/W · a; 0,5·a + 100), en dibujo y medición; la K de
  SMACNA 14-10F sigue con el R/W de la configuración (del lado seguro). Ramales: r y f mínimos de
  la tabla 2 (r ≥ 100–150 mm según el ancho), que el radio anterior ya cumple.
- Pruebas: `tests/test_une_en1506.py`.

## 15. BIM e IFC (`core/bim.py`, `gui/bim.py`, `ifc_post.py`)

| Elemento RedAire | IfcType (FreeCAD) | Clase IFC4 | PredefinedType |
|---|---|---|---|
| Tramo | Duct Segment | IfcDuctSegment | RIGIDSEGMENT (FLEXIBLESEGMENT si material flexible) |
| Codo / reducción / te | Duct Fitting | IfcDuctFitting | BEND / TRANSITION / JUNCTION |
| Difusor / rejilla / boca / toma exterior | Air Terminal | IfcAirTerminal | DIFFUSER / GRILLE / REGISTER / LOUVRE |
| Ventilador | Fan | IfcFan | CVHT: CENTRIFUGALFORWARDCURVED; CHGT: TUBEAXIAL; resto NOTDEFINED |
| Recuperador | Air To Air Heat Recovery | IfcAirToAirHeatRecovery | NOTDEFINED (el catálogo no fija el tipo de intercambiador) |
| Compuerta | Damper | IfcDamper | BALANCINGDAMPER / CONTROLDAMPER / FIREDAMPER / SMOKEDAMPER / BACKDRAFTDAMPER |
| Circuito | — | IfcDistributionSystem | impulsión, retorno, admisión: VENTILATION; extracción, expulsión: EXHAUST |

- Propiedades en el Pset `RedAire_Calculo` (lo que esté PENDIENTE se escribe así).
- FreeCAD exporta clase y Pset; `ifc_post.py` (IfcOpenShell) añade sistemas, IfcRelAssignsToGroup,
  IfcRelServicesBuildings y PredefinedType. Si el FreeCAD no trae IfcOpenShell, el IFC sale sin
  sistemas y se avisa.
- `ifc_post.py` también: mete cada elemento en su **IfcBuildingStorey** (propiedad Planta; la
  crea si no existe; sin planta se queda en el edificio), borra del Pset las propiedades
  auxiliares Puertos/Conexiones una vez creados los puertos, y escribe datos **estándar IFC4**:
  Qto_DuctSegmentBaseQuantities (Length, GrossCrossSectionArea), Pset_AirTerminalOccurrence
  (AirFlowRate en m³/s; AirflowType SUPPLYAIR/RETURNAIR/EXHAUSTAIR/OTHER como valor enumerado) y
  Pset_ManufacturerTypeInformation (Manufacturer, ModelLabel) en terminales y equipos de catálogo.
- **Clasificación GuBIMClass v1.2** (GuBIMCat, `core/gubimclass.py`): `ifc_post.py` escribe un
  IfcClassification y asocia cada elemento a su IfcClassificationReference (IfcRelAssociatesClassification).
  Conductos, piezas y aislamiento por su red: admisión 50.30.40.10, extracción y expulsión 50.30.40.20 (50.30.40.50
  «Extracción de humos» si el ventilador del circuito tiene clase de humos), impulsión 50.30.40.30, retorno
  50.30.40.40. Ventiladores 50.30.10.80, recuperadores 50.30.10.90, silenciadores 50.30.20.20, compuertas
  50.30.20.30, difusores 50.30.50.20, rejillas y tomas 50.30.50.50, cuadro de mando 50.60.20.20, cuadro de bomberos
  50.50.30.20, vigas 20.20.20.20, pilares 20.20.10.10. Sin entrada exacta en la tabla (criterio RedAire): detectores
  de CO/NO₂ 50.40.50.20 «Detector de gases», central de CO 50.30.60, panel de alarma 50.80.50. Los espacios no se
  clasifican (GuBIMClass es de elementos).
- **IDS**: `docs/ids/redaire.ids` (IDS 1.0) fija lo que debe llevar el IFC; se comprueba con
  ifctester en las pruebas y en la CI con FreeCAD real (ver `docs/ids/README.md`).
- Validación en la CI con FreeCAD real: oficina (11 tramos, 4 piezas, 7 terminales, 1 ventilador,
  1 sistema) y recuperador con 4 circuitos (4 sistemas, el equipo en los 4); IFC válido según
  `ifcopenshell.validate` (0 errores). Pruebas: `tests/test_bim.py`, `tests/freecad_real/check_bim.py`.

### Puertos (`core/ports.py`)

- Cada elemento tiene IfcDistributionPort en sus bocas (tramo «a»/«b», pieza «a»/«b», te con
  ramales «r1…», terminal «a», ventilador «b», recuperador una por red), anidados con IfcRelNests,
  PredefinedType DUCT y SystemType del circuito.
- Sentido (FlowDirection): impulsión y expulsión, el aire sale del equipo («a» SINK, «b» SOURCE);
  retorno, extracción y admisión, al revés.
- Conexiones (IfcRelConnectsPorts): tramo → [codo] → [reducción] → tramo; tronco → te → [reducción]
  → paso recto, te → ramales; tramo → terminal; equipo → primer tramo.
- La **te** es pieza propia: cuerpo con la sección del tronco y L1 = mayor ramal + 0,10 m
  (UNE 100717), centrado en el nudo; los ramales nacen en su pared.
- Validación: cada par conectado coincide en posición (< 1 mm) y tiene sentidos opuestos
  (`tests/test_geom3d.py`); en la CI con FreeCAD real, oficina 50 puertos y 25 conexiones (todas
  las bocas unidas), recuperador con sus 4 bocas conectadas, IFC válido.

## 16. Guía de ventilación del Ayto. de Madrid (2026) (`garage_natural.py`, `garage_outlet.py`, `zonas_hs3.py`, `cobertura.py`)

Comprobaciones que pide la guía de comprobación de ventilación del Ayuntamiento de Madrid (uso residencial, ed. 01,
enero de 2026). Solo apartados y valores; las fuentes están en el docstring de cada módulo.

| Qué | Valor | Fuente |
|---|---|---|
| Garaje natural: punto más lejano a una mixta | ≤ 25 m | HS 3 3.1.4.1-1 |
| Garaje natural: mixtas opuestas más próximas | > 30 m → otra equidistante (± 5 %) | HS 3 3.1.4.1-1 |
| Garaje natural: área de mixtas por fachada | 8·qv cm² en cada una | HS 3 tabla 4.1 y nota (1) |
| Garaje pequeño (≤ 5 plazas y ≤ 100 m²) | admisión abajo y extracción arriba, 1,5 m | HS 3 3.1.4.1-2 |
| Robotizado | 3 ren/h humo; 1 ren/h permanente | SI 5-2.2; ordenanza de robotizados art. 6 |
| Salida a zona pisable | 2,5 m de altura, 15 m al hueco, radio 2,5 m | OCAS art. 20.2 |
| Salida a calzada | bajo rasante, v ≤ 4 m/s | OCAS art. 20.3 |
| Salida en cubierta (Madrid) | 1 m sobre edificios en 15 m; obstáculo: 2·h o +1 m | OCAS anexo I.1 y I.3 |
| Residuos y trasteros naturales | mixtas a ≤ 15 m; admisión-extracción 1,5 m | HS 3 3.1.2.1, 3.1.3.1 |
| Trasteros mecánicos | zona común a ≤ 15 m; paso separado 1,5 m | HS 3 3.1.3.2-5 y 6 |
| Escalera protegida | ventanas ≥ 1 m²/planta; conductos 50 cm²/m³, lados ≤ 4, rejillas < 1 m y > 1,80 m | DB-SI anejo A |
| Boca de expulsión híbrida | 1 m (2 m transitable); obstáculos 2-10 m: su altura; ≤ 2 m: 1,3·h | HS 3 3.2.1.5 |

Criterios RedAire: las distancias de 15 y 25 m se miden en línea recta sobre el contorno (muestreo de 0,5 m): es el
mínimo posible del «recorrido libre de obstáculos», así que si la recta pasa del límite no cumple seguro y, si no,
la nota pide mirar el recorrido en el plano. La separación de 1,5 m es entre bordes. La tolerancia del 5 % es sobre
la distancia entre las aberturas opuestas. En robotizados, «parte inferior» = mitad inferior de la altura libre. Con
ventilación mecánica el HS 3 no fija la altura de la boca: RedAire deja 1 m (2 m transitable) salvo que el técnico
ponga otra.

## 17. Gimnasios (`gimnasio.py`, `salidas_aire.py`)

| Qué | Valor | Fuente |
|---|---|---|
| Aire por persona, método A | 8 l/s (IDA 3) | RITE IT 1.1.4.2.3, tabla 1.4.2.1 |
| Aire por persona, CO2 | CO2 producido / 800 ppm | RITE IT 1.1.4.2.3 (locales para el deporte) |
| CO2 producido | 0,00417 l/s por met y persona | HIPÓTESIS (0,005 l/s a 1,2 met) |
| Actividad y m²/persona de cada sala | tabla `SALAS` | HIPÓTESIS |
| Vestuarios, aseos, almacenes | extracción ≥ 2 l/s·m² | RITE IT 1.1.4.2.5 |
| Trazado: pared, cortocircuito, difusor, centro | 0,60 m; 3,0 m; 1,5 m; 20 % del lado | criterio de Juancar; cifras HIPÓTESIS |
| Expulsión en Torrejón de Ardoz | ≤ 0,2 m³/s: 1 m; ≤ 1 m³/s: 2 m y 3,5 m; más, chimenea | PGOU IV.4.2.10 (la cifra de 1 m³/s, deducida: VERIFICAR) |

Trazar local (`trazar_local.py`), propuesta de partida; las medidas las pone después el cálculo:

| Qué | Valor | Fuente |
|---|---|---|
| Recorrido | ventilación por el perímetro, clima del centro a las paredes, los menos cruces | Juancar (2026-12-30) |
| Caudal por rejilla | impulsión 450, retorno 650, clima 800 m³/h | HIPÓTESIS (`gimnasio.*`) |
| Alto del conducto | 350 mm en todo el recorrido | HIPÓTESIS |
| Recto a la salida de la máquina | 1,5 × ancho | manual de montaje CLIMAVER 2026, p. 76 |
| Pasada la última rejilla | 0,70 m y tapa | Juancar (2026-12-09) |
| Cambio de cota | inclinado a 45°, en la dirección de la boca | criterio: con un vertical, el codo giraría la sección |
| Pasos entre salas que se cierran al leer el plano | hasta 10 m | criterio RedAire (`plano_locales.HUECO_MM`) |

Ejemplo a mano: cardio de 100 m², sin personas. DB-SI, 100/5 = 20 personas × 8 = 160 l/s. Entrenando, 100/8 = 13 personas
× max(8; 0,00417 × 5/0,0008 = 26,06) = 338,8 l/s. Manda el segundo: 338,8 × 3,6 = 1.219,8 m³/h.

## 18. Sectores de incendio (`sectores.py`, `fire.py`)

Propuesta sobre la planta; la valida el técnico. Lo que no se sabe sale como duda o PENDIENTE.

| Qué | Valor | Fuente |
|---|---|---|
| Sector por uso y su máximo | m² construidos | CTE DB-SI, SI 1, tabla 1.1 |
| EI de paredes y techos del sector | por uso, altura de evacuación y rasante | CTE DB-SI, SI 1, tabla 1.2 |
| Riesgo especial: nivel, EI, puertas, vestíbulo | por superficie, volumen o potencia | CTE DB-SI, SI 1, tablas 2.1 y 2.2 |
| Escalera que sirve a un aparcamiento | especialmente protegida | CTE DB-SI, SI 3, tabla 5.1 |
| Bombas de PCI, telecomunicaciones, extractores | dentro del sector o aparte, con su EI | lo elige el técnico: la tabla 2.1 no los incluye |
| Paso de tubería exento | sección ≤ 50 cm² | CTE DB-SI, SI 1, 3.2 |
| Trastero sin rótulo | de 1,5 a 15 m², con una puerta, tres o más a un mismo pasillo | HIPÓTESIS, sale como duda |
| Vestíbulo sin rótulo | hasta 25 m², entre dos zonas | HIPÓTESIS, sale como duda |
| Recinto que es el grueso de una pared | menos de 0,50 m de ancho medio | criterio RedAire |
| Superficie construida | útil más los tabiques de dentro | aproximada: avisa a menos del 10 % de un límite |
