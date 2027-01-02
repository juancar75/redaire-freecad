# Ayuda de RedAire

Resumen de bolsillo: **Hoja de ayuda** (R, U, barra Inicio).

## Flujo rápido (como EasyDuct)

0. **Plantas y plantillas DXF** (**R, P**): sin plantas se abre el *Asistente de plantas* (nº de
   sótanos y plantas, cota de suelo y altura libre de cada una, o «No la sé» para estimarla con las
   cotas, y el DXF de cada una, que queda a la cota de su planta). También a mano: añade las plantas con su cota de suelo, la altura del
   eje de los conductos y la de la cara de los terminales; selecciona cada planta e *Importar
   DXF…* (el plano de arquitectura; *Capas…* para quitar mobiliario, textos de otras capas…).
   **Alinear solas las plantas…** cuadra los planos entre sí por sus pilares y te los enseña superpuestos para
   que lo confirmes. A mano: si las plantas no comparten coordenadas, pon en *Origen* el mismo punto de referencia del DXF
   en todas. Para **colocar la plantilla** con el ratón (se engancha a sus esquinas):
   *Origen: 1 clic* (el mismo pilar en todas las plantas → todas cuadran en 0,0), *Escala: 2
   clics* (dos puntos de medida conocida y la medida real), *Alinear con X: 2 clics* (una línea
   que debe quedar horizontal) y *Mover: 2 clics* (desde, hasta). También se pueden teclear.
   *Activar* la planta de trabajo: trazado y terminales salen a su altura y solo se ve
   su plantilla. DWG: RedAire lo lee con su propio conversor (se descarga con un clic la primera vez).
1. **Dibuja el conducto**: *Dibujar conducto* (**R, T**). Pincha la boca del ventilador y luego cada
   cambio de dirección; el recuadro amarillo del panel te dice en cada momento qué hacer. Los ramales,
   con *Sacar ramal (te)*: pincha encima del conducto y sigue. ¿Primera vez? Abre el panel **Pasos**
   (primer botón de la barra Trazado): equipo → conducto → ramales → rejillas → calcular → revisar,
   con el paso que toca resaltado; cada paso es un botón y se marca solo al hacerlo.
2. **Selecciónalo y pon sus terminales**: *Terminales en conducto* (**R, R**). Eliges rejillas en el
   lateral o difusores en el falso techo, modelo, cuántos, caudal, lado (alterno, izquierda,
   derecha o ambos) y márgenes a los extremos. Salen repartidos y conectados: las rejillas con su
   cuello y los difusores con su te, ramal y la boca del plenum, **a ese conducto**.
3. **Calcular e informe** (**R, C**): calcula todas las redes y abre el informe en el navegador
   (resumen, avisos, **listado por recorridos** del ventilador a cada terminal con el camino
   crítico primero y la ΔP acumulada hasta el final, como EasyDuct; tramos, piezas, terminales y
   mediciones UNE).
   Se guarda junto al archivo como `<obra>_informe.html`; a PDF con *Imprimir*.

**Circuito**: al trazar eliges impulsión, retorno, extracción, admisión o expulsión. Cada circuito
va a su red, con su color (impulsión azul, retorno verde, extracción naranja, admisión cian,
expulsión morado), y no se une con los demás aunque se toquen. Al colocar terminales solo salen
los modelos de ese tipo.

**Verticales y otras plantas**: en *Dibujar conducto*, U/D hacen un montante de la longitud del
panel, o «Montante hasta esta planta» sube/baja a la altura de instalación de otra planta. Para
unir con un conducto de otra planta, pincha (en planta) su extremo o su montante: RedAire llega
en horizontal y baja o sube en vertical hasta él. Un circuito que da servicio a varias plantas es
una sola red.

**Despiece de taller** (**R, F**): lista de materiales para comprar (chapa por espesor en m² y
kg, tubo por Ø, piezas, manguitos, cuelgues, rejillas) y despiece con la marca de cada pieza,
sus medidas, espesor y peso, para mandar al taller. Se guarda junto a la obra como
`<obra>_despiece.html` (imprimir) y `.csv` (Excel). Los soportes de rectangular, el aislamiento
y el sellador no se calculan todavía.

**Largo de pieza recta (rectangular)**: según la unión de la red (vaina 1,25 m, perfil 20 1,36 m,
perfil 30 1,31 m). Si tu taller usa otro, ponlo en la red (*LargoPiezaRect*). Cada tramo sale en
piezas enteras más una de ajuste; un resto de menos de 30 cm se reparte con la anterior.

**Tipo de conducto y aislamiento** (propiedades de la red): *TipoConducto* (sin aislar,
aislamiento exterior, pared doble, aislado por dentro), *MaterialAislamiento*,
*EspesorAislamiento* (0 = el mínimo del RITE: 30 mm interior, 50 mm exterior, corregido por la
conductividad del material), *Ubicacion* y *AireTratado*. RedAire avisa si la impulsión de aire
tratado no cumple el RITE IT 1.2.4.2.2, suma el peso del aislamiento a los soportes y mide el
aislamiento exterior en m² por la cara exterior del aislamiento, UNE 92315:2022 cap. 4 (codos por el
arco mayor, reducciones ×1,4; BC3 capítulo Aislamiento y despiece). *Aislado por dentro*: el
conducto nominal crece para que la **sección libre** (nominal − 2·espesor) cumpla velocidad y
fricción, con la rugosidad del forro. En 3D y en el IFC cada tramo aislado lleva su capa de
aislamiento (color amarillo claro): un **IfcCovering INSULATION** unido a su IfcDuctSegment
(IfcRelCoversBldgElements), con tramo que cubre, posición, material, espesor, λ, densidad,
superficie y Qto_CoveringBaseQuantities. Las piezas especiales aún se dibujan sin aislar.

**Precios de preaislados MetalAir** (circular): *ParedDoble* (galva-galva, inox-galva,
inox-inox) y *UnionPreaislado* (manguitos o cierre rápido). Pared doble: se toma la fila con el
Ø interior de cálculo y el menor Ø exterior cuya cámara (D − d)/2 llega al espesor (criterio;
la tarifa no dice el aislante: VERIFICAR); si ninguna llega, la mayor y aviso en el recurso.
Aislado por dentro: tabla de espuma de 10 o 20 mm (la que llega al espesor; con más de 20 mm,
sin precio); Ø < 200 al precio de Ø200 y 20 mm solo desde Ø250 (reglas de la tarifa). En estos
tipos el aislamiento va incluido en la partida del conducto (sin capítulo de aislamiento).

**CLIMAVER** (*TipoConducto* = climaver, *ProductoClimaver*: neto, plus_r, a2_neto, a2_plus
de 25 mm; apta, a2_apta, star de 40 mm). Conducto rectangular de panel de lana de vidrio: la
medida de cálculo es la **interior** y la rugosidad la del panel (0,9 mm, REPRESENTATIVO).
Avisos: más de 18 m/s, clase de presión > 800 Pa (dato del fabricante; la UNE-EN 13403 4.2 lo ensaya a 2,5 veces), extracción de humos de cocina o laboratorio, aire fuera de -30 a 90 °C y montantes de más de 10 m sin soporte adicional (UNE-EN 13403 apartado 5, pp. 10-11), panel no apto para exterior
(solo STAR), RITE con λ 0,032 (25 mm vale en interior; en exterior hace falta 40 mm) y retorno
con fijación interior cada 400 mm. Soportes y refuerzos según el manual de montaje CLIMAVER
2026 (pp. 89-92). Medición por la cara exterior según UNE 92315:2022 cap. 3 (tramos por su eje y piezas:
codo por la cara exterior, reducción con la sección mayor, ramal hasta la cara exterior opuesta del principal, y los finales pasada la última rejilla; la norma no da fórmula para las tapas y no se suman); el BC3 lleva la partida «Conducto CLIMAVER …» valorada con la lista de precios Isover
febrero 2026 (€/m² de panel con el rendimiento de pliegues y solapa; configuración
`tarifa_paneles`) y el despiece, el panel en m² (añadir 10-15 % de merma en piezas
irregulares). En 3D e IFC los tramos rectos van a medida exterior, sin IfcCovering (el panel es
el conducto); las piezas especiales aún a medida interior.

*MedicionAislamiento* (CLIMAVER y aislamiento exterior): **une92315** (cara exterior con
piezas, por defecto) o **ejes** (cara exterior entre ejes, sin sumar ni restar piezas, como la
partida de CYPE). *MermaPanel* (10 % por defecto): va al rendimiento del panel en el BC3 y a la
cantidad del despiece, no a la medición. La partida CLIMAVER lleva también la cinta (1,5 m/m²,
criterio tomado de CYPE; Cinta CLIMAVER 360, o la de STAR) a PVP de la lista Isover.

**Soportes**: en rectangular, pares de varillas (o flejes) y trapecio según SMACNA 2005 (tablas
5-1M y 5-3M, con su carril equivalente); en circular, cuelgues SMACNA C-10. Todos se comprueban
con la UNE-EN 12236 (anclaje ×3, varillas ×1,5, flecha del trapecio ≤ 0,4 %). La separación
es *SeparacionCuelgues* de la red (0 = la máxima de SMACNA). Si alguien puede acceder al
conducto o cuelgan componentes de él, pon esa carga en *CargaAdicionalSoporte* (kg). Salen en la
tabla Soportes del informe, en el BC3 y en el despiece.

Atajos: R, P plantas · R, T trazar · R, F despiece · R, R terminales en conducto · R, D calcular · R, C calcular e informe.

### Paso a paso clásico

1. **Dibuja la ruta** con **Dibujar conducto** (primer botón de RedAire) o con *Línea* / *Polilínea* (barra *Dibujo*). Mide en mm; las T se pueden dibujar sin cortar la línea principal.
2. **Coloca rejillas**: botón *Colocar rejillas*, pincha en la ruta (Ctrl+clic para varias), en un extremo o a mitad de tramo, y da el caudal. Calcula solo.
3. **Listo**: se abre el panel de resultados y se dibujan los conductos en 3D.

El equipo se coloca solo en el único extremo libre sin rejilla. Si hay varios extremos libres, usa *Colocar ventilador* (también para meter su curva o pérdidas internas: filtros, baterías…).

## RedIFC: RedAire y RedAgua

**RedIFC** es el nombre del conjunto. Son dos bancos en el desplegable de FreeCAD, y se instalan y actualizan juntos. **RedAire Conductos** es la red
de aire, con sus usos y ambientes. **RedAgua** (tuberías de agua)
tiene ya el ambiente **Suelo radiante**, con la bomba de calor y los fancoils para refrescar, **en pruebas**: solo se ha probado con viviendas
inventadas, así que revisa el resultado antes de usarlo en una obra. **Clima**, **Fontanería** y **PCI** están en preparación. El ambiente se elige al
entrar en RedAgua, se guarda en el proyecto y se cambia con el botón *Inicio*.

Los dos trabajan sobre **el mismo proyecto**: las mismas plantas, planos de base, vigas y pilares. Lo dibujado en uno
se ve en el otro, pero **solo se modifica desde el suyo**: si pinchas un conducto desde RedAgua, no se selecciona y la
barra de estado te dice de qué banco es.

## Barras y atajos

Barras como la cinta de EasyDuct (y los mismos grupos en el menú RedAire):

| Barra | Botones (atajo) |
|---|---|
| Edificio | Plantas y plantillas DXF (R, P) |
| Trazado | Pasos (modo guiado) · Ventilador/UTA (R, Q) · Dibujar conducto (R, T) · Sacar ramal (te) · Colocar y conectar · Rejillas con imán (R, G) |
| Editar red | Red (R, N) · Rejillas en conducto (R, R) · Conectar · Pérdida adicional · Silenciador S&P SIL · Copiar o mover red (R, O) |
| Climatización | Difusores (R, H) · Flexible (R, J) · Fancoil (R, K) · Recuperador |
| Cálculo | Calcular (R, D) · Actualizar resultados (R, A) · Dimensionar de nuevo · Ver resultados (R, V) · Consultar (R, S) · Mostrar/ocultar avisos (R, W) |
| Documentos | Calcular e informe (R, C) · Etiquetas y plano DXF (R, E) · Despiece (R, F) · BC3 (R, X) |
| BIM | Modelo BIM (R, B) · Exportar IFC (R, I) |

Cada botón tiene su icono (se generan con `tools/make_icons.py`).

## Fancoil (R, K)

**Colocar fancoil**: pincha el extremo de la línea donde va. Es el origen de su red (como el
ventilador). En sus propiedades: marca y modelo, *CaudalesFancoil* y *PresionesFancoil* (caudal
nominal y presión estática disponible del fabricante en V1, V2, V3) y *VelocidadFancoil* (auto
= la más baja que cumple). RedAire compara a caudal nominal (criterio) con lo que pide la red y
avisa si no llega; sin datos queda PENDIENTE. Con *CatalogoFancoil* eliges un modelo de catálogo: **Daikin FWD-AF**
(conductos, 4 tubos, 04 a 18: caudal y presión disponible a velocidad baja y alta, potencias,
caudal de agua y ΔP de las baterías, conexiones) y **Daikin FWD-AT** (2 tubos, 04 a 18, mismos
datos; calor con agua 45/40 °C; el AF calienta con 65/55 °C). Conexiones de las baterías (principal
y adicional): rosca macho 3/4" (04-10) y 1" (12-18). La velocidad media viene como dato (caudal y potencias): Daikin no
publica su presión disponible. El informe da la velocidad elegida y el
agua de la batería a esa velocidad (dato para la red de tuberías). Botones distintos: ventilador/UTA (rueda en caja
con salida), fancoil (batería y ventilador, con impulsión abajo) y recuperador (aspa de flujos).

## Consultar y avisos (R, S · R, W)

**Consultar** abre una ficha en el panel: pincha un tramo, una pieza o una rejilla y sale su
cálculo (caudal, medida, velocidad y su límite con la fuente, pérdida unitaria, ΔP de fricción,
de piezas y acumulada, chapa, soportes, aislamiento; en piezas el K y su tabla; en rejillas la
medida, ΔP, exceso sobre el camino crítico, LwA, Vk, alcance y la regla de colocación) y sus
avisos. **Mostrar/ocultar avisos** pone una bola roja sobre cada elemento con avisos (se rehacen
al recalcular); con Consultar abierto, pincha cerca de ella para leer el aviso.

Las **etiquetas** que muevas (herramienta Mover de Draft) u ocultes (barra espaciadora) se
conservan al rehacerlas, también en el DXF.

## Rejillas con imán (R, G)

Como en EasyDuct: con **Colocar rejillas** la rejilla sigue al ratón y, al acercarla a un
conducto, **se pega a la cara más cercana**:
- **lateral** izquierda o derecha (rejilla vertical; alto ≤ alto del conducto − 50 mm);
- **abajo** o **arriba** (en planta, con el ratón dentro del conducto: abajo; la tecla **T**
  cambia a arriba; en rectangular, lado transversal ≤ ancho − 50 mm; en circular solo abajo);
- **frontal**, más allá del final libre de un conducto.
Se desliza por el eje en pasos de 50 mm y se pinta **verde** (bien), **ámbar** (se puede, pero
el recto desde el codo, te o reducción anterior es menor que 1,5 × el lado mayor, en impulsión)
o **rojo** (ninguna medida del modelo cabe en esa cara, o se solapa con otra rejilla: hueco de
100 mm). Clic: queda puesta, con su cuello y conectada. **R** gira la rejilla, **Retroceso**
deshace la última, **Esc** termina y calcula. En el panel: modelo, caudal, LwA y medida fija
(vacío = la elige RedAire con la regla de la cara). Si el conducto aún no está calculado se usa
una medida provisional (400×300 o Ø315) hasta calcular. Con puntos ya pinchados en la ruta,
pone una rejilla en cada uno, como antes.

**Modo guiado**: el recuadro amarillo de arriba (y la barra de estado) cambia con el color de la
rejilla: *VERDE · clic para ponerla*, *ÁMBAR · se puede, con aviso: …* o *ROJO · aquí no cabe: …*,
con lo que hay que hacer (moverla, girarla con R, otra cara con T). Si pinchas en rojo, no se pone y
dice por qué.

## Dibujar conducto (con el ratón)

Botón **Dibujar conducto**: se dibuja como una línea de SketchUp/3skeng, a la **altura de trabajo**
del panel (2800 mm por defecto, se recuerda): pinchas en planta y el punto cae a esa cota.

**Modo guiado**: arriba del panel, un recuadro amarillo dice qué toca ahora (1 · origen, 2 · siguiente
punto, 3 · seguir o terminar) y qué pasará al pinchar donde está el ratón («boca del equipo», «final
de un conducto», «aquí saldrá una te»…). Lo mismo sale en la barra de estado, abajo. Lo que casi
nunca se toca (ejes, montante, planta, sección fija) va aparte, en *Más opciones*. Al terminar, la
barra de estado dice el siguiente paso.

**Sacar ramal (te)**: igual, pero el primer clic tiene que caer sobre un conducto (ahí sale la te);
si pinchas en vacío, avisa y no pone el punto.

**Ventilador sin modelo**: el conducto se engancha a su punto al pinchar cerca (antes había que
acertar a mano).

- **Origen**: pincha en el equipo, en el final de un conducto (se engancha, también si está a
  otra altura: adopta su cota) o en un punto libre.
- **Ejes**: cerca de X o de Y el tramo se alinea solo. Teclas **X**, **Y** (forzar), **A** (auto),
  **L** (libre, en diagonal), o el desplegable *Ejes*.
- **Longitud**: teclea los mm (en la vista o en el campo *Longitud*) y **Enter**: el tramo va hacia
  donde apunta el ratón.
- **Montantes**: **U** sube y **D** baja lo que diga *Montante* (500 mm por defecto) y sigues
  trazando a la nueva cota; los dos codos los pone el cálculo. Cambiar *Altura de trabajo* con
  puntos ya dados también hace montante.
- **Te**: pincha en mitad de un conducto existente y sigue: el tramo se parte y sale la derivación.
- **Retroceso** deshace el último punto. **Esc**, **Enter** o **Aceptar** terminan y calculan;
  *Cancelar* pregunta antes de tirar lo trazado.
- Engancha también a muros, pilares y demás objetos del modelo (enganches de Draft).

Lo trazado queda como líneas normales («Conducto»): se pueden mover o borrar como cualquier línea
y la red se recalcula.

## Colocar y conectar difusores y rejillas (como Revit)

Botón **Colocar y conectar terminales**: eliges tipo, modelo, caudal y la **altura de la cara**
(el falso techo, 2600 mm por defecto) y vas pinchando donde va cada difusor o rejilla. Cada uno se
conecta solo al **conducto horizontal más cercano**: te en el conducto, ramal perpendicular y
bajada hasta el terminal.
Si pinchas junto a la **punta libre** de un conducto (a menos de 30 cm, o más allá), no pone te:
el conducto sigue desde su punta hasta el terminal (así no queda un tramo sin caudal en fondo de saco).
En zonas comunes, el recuadro dice además en qué local está el ratón y su caudal exigido.

**Modo guiado**: el recuadro amarillo de arriba dice qué hacer y, al mover el ratón por la planta,
a qué distancia está el conducto al que se conectará; una línea naranja discontinua lo une con él.
Si no hay conductos del circuito elegido, lo avisa antes de pinchar.

- Los **difusores de catálogo** (DF-RO, DF-RA, DF-RQ) llevan su **plenum de conexión lateral**
  con las medidas de la guía KOOLAIR: el ramal llega en horizontal a la boca del plenum, mirando al
  conducto, y la placa queda justo donde pinchaste. Si el difusor está casi debajo del conducto y no
  cabe la conexión lateral, se conecta por arriba (te avisa). Si cambias el caudal o la medida y
  cambia el tamaño del plenum, vuelve a conectarlo.
- **Rejillas en el lateral de un conducto rectangular** (KOOLAIR 20-DH, 20-SH...): dibuja un tramo
  corto (hasta 1 m) del eje del conducto hacia el lado y pon la rejilla en su extremo. Ese cuello sale
  de la medida de la rejilla (p. ej. 300x150), sin reducción, y la rejilla mira hacia el local.
- **Reglas de colocación de rejillas** (en conducto rectangular, si no fijas la medida): en el
  lateral, el alto de la rejilla no pasa del alto del conducto menos 50 mm; al final de un tramo,
  la rejilla se adapta al conducto (la medida que da el caudal y el ruido y mejor encaja en la
  cara). Si ninguna cabe, te avisa y mide la transformación. La regla aplicada sale en la columna
  **Colocación** de Terminales.
- **Retorno, extracción y admisión**: las tes y reducciones se calculan con las tablas de flujo
  convergente de SMACNA (el aire se junta camino del ventilador). Usa rejillas de retorno
  (22-5, 20-45-H…): si pones una de impulsión en una red de retorno, te avisa y el cálculo no
  sale validado.
- **Distancia a codos y piezas** (solo impulsión y expulsión): te avisa si una rejilla tiene menos de 1,5 veces el lado mayor
  del conducto de recto desde el codo, te, reducción o compuerta anterior (criterio, se cambia en
  la configuración: `"rejillas": {"dist_min_piezas": 1.5}`). Es un aviso: el cálculo sigue valiendo.
- Si la te cae a menos de 300 mm de un extremo del tramo, se corre hacia dentro y el ramal hace una
  L (te avisa en el panel).
- **Retroceso** deshace el último; **Esc** o **Aceptar** terminan y calculan.
- Las rejillas de conducto (21-SVC/21-DVC) van sobre el propio conducto: usa *Colocar rejillas*.

¿Ya tenías terminales puestos fuera de la ruta? Selecciónalos y pulsa **Conectar terminales
seleccionados**.

## Etiquetas y plano DXF (R, E)

**Etiquetas y plano DXF** calcula todas las redes y (modo **leyenda**, por defecto) pone en
planta solo marcas cortas (T3 en cada tramo, R-01 en cada rejilla, el nombre del equipo) y los
datos en una **leyenda** a la derecha de la red: equipos (caudal y presión), conductos (tramo,
medida, caudal, velocidad) y terminales (los iguales en una fila con sus marcas y unidades). Con
`etiquetas.modo = "completo"` los datos van escritos en planta:
- pone en el modelo (grupo *Etiquetas RedAire*) la medida, caudal y velocidad de cada tramo, el
  arranque de cada montante, el nombre, modelo, medida y caudal de cada terminal y el caudal y la
  presión del equipo; al repetirlo se rehacen, no se duplican;
- escribe un DXF por planta (`<obra>_plano_<planta>.dxf`, R12, capas RA_EJES, RA_CONDUCTOS,
  RA_TERMINALES, RA_ETIQUETAS y RA_LEYENDA) en las **coordenadas del DXF de arquitectura** de esa planta
  (deshace origen, escala, giro y desplazamiento): en GstarCAD/AutoCAD se inserta como
  referencia en 0,0 y casa con el plano.
Plantillas, altura de texto (150 mm), largo mínimo de tramo etiquetado (0,60 m: sin cuellos de
rejilla) y separación en la configuración, `etiquetas` (criterios).

## Colores

Cada tipo de elemento sale de un color en la vista de FreeCAD, en el modelo BIM y en el IFC
(estilos IFC: lo ven todos los visores):

| Tipo | Color |
|---|---|
| Conductos y piezas | gris galvanizado |
| Difusores | naranja |
| Rejillas (también las de conducto) | azul |
| Tomas exteriores | verde |
| Compuertas | rojo |
| Ventilador y recuperador | azul oscuro |

Se cambian en la configuración (`colores`, RGB de 0 a 1).

## Cambiar y recalcular

- Selecciona una rejilla y cambia en *Propiedades*: **Caudal**, **Modelo** (catálogo KOOLAIR o *manual*), **Medida** (vacío = automática) y **LwAMax**.
- Doble clic en *RedConductos* abre los criterios: tipo de red (impulsión / retorno / extracción), forma (circular / rectangular / oval), método (fricción o velocidad), Pa/m, velocidades máximas, altura fija, material, clase de presión y estanquidad, cuelgues.
- Al cambiar una propiedad, FreeCAD recalcula. *Calcular* fuerza el cálculo y recoge líneas y rejillas nuevas.
- **Clase de presión según el ventilador**: con *ClasePresionAuto* marcada (por defecto), cada red toma la clase de construcción SMACNA (125, 250, 500, 750, 1000, 1500 o 2500 Pa) que cubre la presión máxima de la curva de su ventilador. El informe dice de dónde sale. Desmárcala para fijar la clase a mano.
- **Ruido** (R, 6): el extractor en la ventana del vecino (descarga, aspiración o radiado) y las rejillas de un local, frente al RD 1367/2007, con el silenciador que lo arregla. La potencia sonora por bandas de cada ventilador (fichas EasyVent; estimada con la serie si el modelo no tiene ficha; o la que escribas en *EspectroLwA*) sale en el informe y en el IFC.
- **Rectangulares grandes con refuerzo**: si la tabla 2-47M del SMACNA (2005) no da espesor sin refuerzo, RedAire toma el espesor y la clase de refuerzo de las tablas 1-3M a 1-9M del SMACNA (1995), con la separación entre uniones del sistema elegido. En el presupuesto sale como partida aparte «con refuerzo SMACNA clase X». Si el conducto se sale de la tabla, queda «VERIFICAR».

## Circuitos y plantas (desglose de mediciones)

Cada red es un circuito. Doble clic en *RedConductos* y rellena:

- **Tipo de red**: impulsión, retorno, extracción, admisión (aire exterior) o expulsión. Cambia las velocidades por defecto y el signo de la presión (impulsión y expulsión en sobrepresión; el resto en depresión).
- **Planta / zona**: p. ej. *Sótano 1*.
- **Circuito**: p. ej. *UTA-01* (vacío = nombre de la red; puedes renombrarla en el árbol).

Varios circuitos en el mismo documento: selecciona las líneas de uno y pulsa *Crear red de conductos* (queda con sus líneas); lo que no sea de ninguna red lo recoge una red automática al pulsar *Calcular*. Repite por circuito. Si un mismo circuito tiene varios ventiladores, cada uno con sus conductos sin unir a los del otro (p. ej. las dos redes de extracción de una planta de garaje), cada uno es su propia red automática; lo que dibujes después unido a una de ellas va a esa red.

En **Mediciones BC3…** van todas las redes del documento: las partidas iguales se juntan y su medición sale **desglosada por circuito** («Impulsión · Sótano 1 · UTA-01»), con subtotal de cada uno.

## Recuperador de calor

1. Dibuja y etiqueta las cuatro redes: **impulsión**, **admisión** (toma de aire exterior), **retorno o extracción** y **expulsión**. Cada una con su rejilla o persiana al final; el equipo va en su extremo libre.
2. Menú **RedAire → Recuperador de calor**: lo coloca y lo enlaza con las redes por su tipo (si hay una de cada; si no, enlázalas en sus propiedades).
3. En sus propiedades elige **Familia** (Luymar UR-EC, ARFIT ECOEVO 3, S&P CAD-COMPACT), **Modelo** (*auto* = el más pequeño que cumple) y la **filtración** de cada lado.

Cada ventilador tiene que vencer **sus dos redes en serie** (admisión + impulsión; retorno + expulsión). La pestaña **Equipos** da, por lado: caudal, Pa necesarios, Pa disponibles en la curva del catálogo, margen y estado (CUMPLE, NO CUMPLE, FUERA DE CURVA o PENDIENTE). Avisa del desequilibrio impulsión/extracción y de la obligación de recuperar del RITE (expulsión > 0,5 m³/s).

**Cómo se dibuja.** El recuperador es una caja con la medida del catálogo y sus **cuatro bocas** con cuello
(circulares Ø o rectangulares, según el modelo): en un extremo la **admisión** y la **expulsión** (lado
exterior) y en el otro la **impulsión** y el **retorno** (lado interior), con la impulsión y la admisión del
mismo lado. La propiedad *Bocas* da la medida y el punto de cada una. Si al colocarlo falta alguna red, deja
un **arranque** de 600 mm en esa boca con su circuito: sigue trazando desde su punta. Gíralo con su
*Placement* (ángulo en Z) y las bocas giran con él. Con *AjustarABocas* (activado) los primeros 300 mm de
cada red (criterio) toman la medida de la boca (p. ej. Ø315) y en el nudo siguiente sale la **transformación** a la medida de
la red, con su ΔP (SMACNA), su medición, su 3D y su partida; las medidas fijadas por ti mandan. La disposición de bocas es genérica (criterio): si el
equipo real las tiene en otras caras, traza las redes hasta donde estén.

**Embocaduras de rejilla.** Cuando una rejilla de pared o una persiana va al final de un conducto
y su medida no coincide con la cara del conducto, RedAire pone una **embocadura**: transformación
piramidal de chapa de la cara a la boca de la rejilla. Largo: cada lado abre o cierra con el ángulo de las
reducciones (30°, criterio) y al menos 100 mm. Su ΔP (SMACNA, tabla de transiciones) se suma a la de la
rejilla en el camino crítico; se mide como reducción UNE 100716, se dibuja (con aislamiento si la red va
aislada) y sale en el IFC como IfcDuctFitting TRANSITION. La rejilla va con su L en el ancho del conducto
y se gira solo si así no cabe. Los cuellos de rejilla lateral ya se hacen a la medida de la rejilla: no
llevan embocadura.

**Flexible a difusores (tipo Biflex).** Botón *Flexible a difusores* (R, J) en Trazado: lo pone en las redes
seleccionadas (o en todas si no hay selección) y, pulsado otra vez, lo quita; es la propiedad de la red
*FlexibleDifusores*: la conexión de cada difusor
se hace en flexible circular desde el difusor hacia arriba por su ramal, hasta 1,5 m (RITE IT 1.3.4.2.10.3:
UNE-EN 13180, totalmente desplegado, curvas de radio ≥ Ø, conexión ≤ 1,5 m; si el tramo del difusor es más
largo, avisa). Pérdidas: flexible desplegado «medium rough» (ε 0,91 mm) por el factor de compresión PDCF
de la ASHRAE Duct Systems Design Guide 2019 (fig. 2-3, pág. 34), con la compresión de *CompresionFlexible*
(4 % por defecto, el máximo que admite la guía, pág. 33); las curvas del propio flexible con K 3,3 (la guía da
de 0,9 a 3,3 sin tendencia, pág. 35: lado seguro). No se mide como chapa: el presupuesto lleva su partida en
ml por conexión y un manguito por conexión (MetalAir «manguito fibra/biflex», pág. 5 de la tarifa). En el IFC
sale como IfcDuctSegment FLEXIBLESEGMENT.

**Planos con cajetín (R, M).** Saca una lámina por planta en PDF (para imprimir a tamaño real) y en
DXF a escala de papel: arquitectura de la plantilla, conductos con flechas de sentido del aire, marcas,
leyenda y cajetín con la firma a la derecha. Elige solo el formato (A3 a A0) y la escala normalizada
(1:100 o mayor si cabe; si no, hasta 1:200); se puede fijar en `lamina` de la configuración. La obra es el
nombre del documento; la empresa y el autor, las propiedades del documento «Empresa» y «Creado por».
Las etiquetas del modelo se ponen al día solas tras cada recálculo, una vez pedidas con «Etiquetas y
plano DXF».

**Zonas de mantenimiento.** En las láminas se dibuja, rayado, el espacio libre de servicio de cada
fancoil, recuperador y compuerta cortafuegos, con su marca (ZM-01…) y una tabla con el fondo, la fuente
(manual y página) y los tramos que pasen por dentro (aviso). Si el fabricante no da la distancia se ponen
600 mm por criterio y se marca PENDIENTE. El lado se elige en el objeto: LadoMantenimiento (recuperador; por defecto el lateral
del cuadro eléctrico, que se indica en LadoCuadroElectrico), LadoAgua y ValvulasFancoil (fancoil),
LadoMecanismo (compuerta cortafuegos).

**Frío del fancoil.** Con un fancoil de catálogo Daikin FWD, RedAire da la potencia frigorífica total y
sensible, el caudal de agua y la pérdida de carga de la batería al caudal de aire que pide la red. Los
saca de las tablas del fabricante (4TW60222-1), con el aire de entrada (AireFancoil) y el agua fría
(AguaFriaFancoil) que elijas. Si el caudal se sale de la tabla, no extrapola: da el valor del extremo y
avisa. En los FWD-AT da también la calefacción (AireCalorFancoil y AguaCalienteFancoil).

**Conexiones de equipos.** Cada fancoil y recuperador lleva sus conexiones de agua (AI/AR fría, CI/CR
caliente), condensados (C), refrigerante (RL/RG) y eléctrica (E), con su medida y su fuente, en la
propiedad PuertosEquipo. En la lámina salen con su símbolo y código (círculo lleno: tubería; con aspa:
eléctrica) y en la leyenda, la tabla «Conexiones de equipos». En el IFC son IfcDistributionPort de
tubería o de cable, para que los instaladores de fontanería y electricidad sepan dónde llegar. La cara
de cada conexión sale del fabricante; la posición exacta sobre la cara se marca VERIFICAR cuando el
plano no la da en texto.

**Anclajes de las rejillas.** Con la herramienta de rejillas con imán, al acercarte a un conducto se
encienden en su cara los puntos de anclaje: primero posible, primero con recto suficiente tras la pieza
anterior, centro del hueco y último posible. Cerca de uno, la rejilla se engancha a él.

**Copiar o mover red.** Pulsa «Copiar o mover red» y sigue el recuadro: pincha un conducto (se coge su red
entera con rejillas, compuertas y ventilador) o usa lo seleccionado; elige copiar o mover, planta de destino,
giro y simetría; pincha el punto base y luego el destino, con vista previa. Conserva la altura sobre el suelo
y los datos de cada elemento, y calcula al terminar. Retroceso vuelve un paso, Esc cancela.

**Alineación.** Con el imán, si la rejilla puede quedar a la misma X o a la misma Y que otro terminal ya
puesto, aparece el anclaje «alineada con R-xx». Cerca de él, la rejilla se engancha y una línea
discontinua la une con ese terminal.

**Rejillas enfrentadas.** Con una rejilla ya puesta, al acercar otra a la cara contraria del conducto
aparece el anclaje «enfrente de R-xx»: las dos salen de la misma te (cruz). Es lo habitual en la
extracción de garaje a dos caras.

**Imán en las bocas.** Al trazar un conducto, el ratón se pega a la boca libre de un recuperador o
fancoil y el primer tramo sale alineado con ella. En los ventiladores de catálogo (CVHT, CHGT, TD), tanto
la impulsión como la aspiración; en los fancoils, también la toma de aire trasera.

**Codo de tacón.** Si el codo de radio no cabe entre los nudos (contando la embocadura de la rejilla y el
codo siguiente), RedAire pone un codo de tacón: garganta en escuadra y talón achaflanado. Su K es la del
codo a inglete de SMACNA Duct Design 1990, tabla 14-10D con la corrección por Reynolds de la nota 2
(pp. 14.19-14.20), del lado seguro, y el cálculo lo avisa.

**Piezas de fibra (CLIMAVER, Método del Tramo Recto).** Con *TipoConducto* = climaver, los codos llevan la
K del ensayo de Isover (manual de montaje CLIMAVER 2026, anexo III, tabla 2, p. 105, sección 390x310, la
mayor ensayada): redondo 0,75 o de tres piezas 0,60, a elegir en *CodoClimaver*; otros ángulos, por el
factor de ángulo de la configuración. El de tres piezas se dibuja con sus dos ingletes (dos cambios de 45°,
anexo III p. 101; avisa si la pieza central no llega a 15 cm). Las reducciones salen con la relación 7 a 1
(p. 64) y, si el tramo recto a la salida del equipo es menor de 1,5 veces su lado mayor, avisa (p. 76). Las
piezas se dibujan a medida exterior del panel. Los registros, en fibra, son puertas de acceso (pp. 83-85).

**Registros de inspección y limpieza (UNE-EN 12097:2007).** Propiedad de la red *RegistrosLimpieza*
(activa por defecto). RedAire coloca los registros solo, recorriendo la red desde el equipo: uno a la salida
del equipo, uno a cada lado de cada compuerta o componente en línea (apartado 4.3, pág. 10) y otro en cuanto
un tramo pasaría de un cambio de sección, de un cambio de dirección de más de 45° o de 7,5 m desde el registro
anterior (4.4, pág. 10); en los montantes, abajo y arriba (NOTA de 4.4). Contar solo aguas abajo deja del
lado seguro (puede sobrar alguno). La abertura mínima A x B (A según el eje) sale de la tabla 1 (circular,
pág. 8) o de la tabla 2 (rectangular por el lado S donde va, pág. 9); en rectangular va en la cara inferior
y pasa a la lateral si no cabe con 25 mm de marco (criterio). Por debajo de Ø100 no hay tabla: aviso. Sale en
el informe (tabla de registros con motivo y apartado, que es lo que pide el 4.1), en el presupuesto
(capítulo «Registros de inspección y limpieza», ud por medida y si va aislado; sin precio de tarifa), en 3D
(placa morada), en el DXF (capa RA_DET_REGISTROS con marca) y en el IFC (IfcDuctFitting USERDEFINED,
ObjectType ACCESSPANEL). Las rejillas, difusores y tomas cuentan como abertura (se desmontan, 4.2.1,
p. 6): se quitan los registros de 4.4 a cuyo tramo ya se llega desde un terminal u otro registro dentro de
los límites, en cualquier sentido.

**Detalles en DXF.** *Eje de corte* (R, L): dos clics en planta; letra automática (A, B…) y se mira a la
izquierda del primer punto al segundo (*InvertirVista* lo da la vuelta). *Exportar vista* (R, Z): saca a DXF lo
que ves en la vista activa (planta, alzado o la que tengas, con el encuadre de la pantalla): contornos
reales sin aristas ocultas, aislamiento en discontinua (capa RA_DET_AISLAMIENTO), marcas numeradas con
leyenda de datos del cálculo y, por cada eje de corte, su sección con el aislamiento rayado. Textos y
marcas a escala 1:20. Capas RA_DET_* para insertarlo en tu lámina de GstarCAD.

**Normativa del recuperador.** Con *HorasFuncionamiento* (horas al año) aplica la **tabla 2.4.5.1 del RITE
(IT 1.2.4.5.2)**: eficiencia mínima y pérdida de presión máxima según horas y caudal de aire exterior, y la
compara con la eficiencia del fabricante (se indica de qué tabla sale: seca de invierno en Luymar, la menor de la
tabla de rendimiento en S&P, la ErP en ARFIT). La ΔP del intercambiador sola no viene en estos catálogos (va
dentro de la curva): queda como dato a pedir. Comprueba también el **Reglamento ErP 1253/2014** (UVNR
bidireccional desde 2018): eficiencia térmica ≥ 73 % y, si el fabricante declara SFPint, su límite
(1100 + E − 300·q/2 con q < 2 m³/s; 800 + E con q ≥ 2; E = (η − 0,73)·3000). En S&P indica además la consigna mínima (4–10 V) que basta. El recuperador sale en el BC3 (capítulo Equipos).

Las curvas se han leído de las gráficas de los catálogos: ver la fuente y la precisión en la pestaña Equipos.

## Ventilador de catálogo (garajes, extracción, desenfumado)

Coloca el ventilador con *Colocar ventilador* y en sus propiedades elige **Catalogo**:

- **Casals BOX-RLF** (cajas centrífugas a reacción 400ºC/2h, EN 12101-3), serie completa de 50 Hz (16 modelos: 400 a 710 de 4 polos, 450 a 800 de 6 polos y 500 a 710 de dos velocidades 4/8 polos). Seis llevan la curva de su ficha del selector (500, 560, 630 y 710 T4; 710 y 800 T6; el punto ErP cae en la curva, ±0,6 %). Los otros diez se derivan de ellas por semejanza, ajustados al caudal máximo y al punto ErP que publica Casals; lo dice su nota y conviene confirmarlos con la ficha.
- **Biblioteca propia** (R, 5): tus rejillas y ventiladores de cualquier fabricante, desde su ficha (pegando la tabla de Excel o del PDF), guardados en tu carpeta de usuario; salen en los desplegables como los de serie y se exportan e importan. Un ventilador propio con el mismo nombre que uno de serie lo sustituye.
- **S&P CHAT-N** (cajas centrífugas 400ºC/2h), serie completa: 4 polos (400 a 710), 6 polos (560 a 800) con curvas a 30, 40 y 50 Hz del catálogo, y 4/8 polos (450 a 710) con velocidad alta y baja (la baja por semejanza). La CHAT/4-630-N y la CHAT/6-800-N usan las curvas del selector EasyVent (25 a 50 Hz). Por debajo de 50 Hz, con variador. En esos dos modelos el catálogo da entre un 5 y un 20 % más de presión que EasyVent en el tramo medio: compruebe el elegido con EasyVent.
- Curvas **comprobadas con el selector EasyVent de S&P** (2026-12-05): CHGT/4-560-6 14°, CHGT/4-710-5 18° y 20° y CHGT/4-800-3 24° coinciden con la ficha dentro del ±2 % en todo el tramo útil; el punto de trabajo, dentro del ±1 %.
- **S&P CVHT** (cajas a transmisión, 400ºC/2h): RedAire calcula las **rpm** mínimas, de 50 en 50, que dan el caudal y la presión de la red.
- **S&P CHGT** (helicoidales desenfumado, 4 o 6 polos, 300 o 400ºC/2h): elige el **ángulo de álabe** mínimo y da la potencia de motor de la tabla ErP. Con **TemperaturaHumos** limitas a los modelos certificados a 300 o 400ºC/2h.

**ModeloVentilador** y **Ajuste** en *auto* buscan el más pequeño que cumple; también puedes fijarlos. El Resumen y la pestaña Equipos dan Pa necesarios, disponibles y margen. Sale en el BC3 (capítulo Equipos) desglosado por circuito.


### Accesorios de montaje (S&P)

Al elegir un ventilador de catálogo, en sus *Propiedades* sale el grupo **Accesorios** con una casilla
por accesorio de su catálogo, con el código exacto para ese modelo:

| Serie | Accesorios | Fuente |
|---|---|---|
| CVHT | Acoplamiento elástico ACOP RECT F400 (aspiración / descarga), viseras CVD / CVA, antivibratorios PAVZ, tapa intemperie CHTI | catálogo CVHT, PDF pp. 7-8 |
| CHGT | Acoplamiento ACOP RECT CHGT/CGT F400 (aspiración / descarga), visera CVD, persiana de sobrepresión PER-CR | pág. 330 |
| TD-SILENT | Antirretorno MCA-S, enderezador MPC-S, acoplamiento a rectangular MAR-S, rejilla MRJ-S | págs. 30-31 |

- Marcadas al empezar: las de montaje habituales (acoplamiento en la boca con conducto, antivibratorios,
  antirretorno en los TD). Las demás, si las quieres.
- Los que van **en línea** (acoplamiento, antirretorno, enderezador, adaptador) alargan la boca: la caja se
  retira lo que miden y el conducto arranca donde acaban.
- **Boca libre** (la que no lleva la red: aspiración en impulsión/admisión, descarga en extracción): al elegir el
  ventilador de catálogo RedAire **pregunta qué lleva**, y luego se cambia en *Accesorios → BocaLibre*:
  - *libre*; *conducto* (acoplamiento elástico a otro conducto, p. ej. la expulsión de una extracción);
  - *persiana* (solo descarga, CHGT), *visera* (CVHT, CHGT) o *rejilla* (TD), las del catálogo de ese modelo.
- En la boca con la red: acoplamiento elástico (o adaptador rectangular en los TD) y transición, con sus casillas.
- Antivibratorios: 4 o más (peso con el motor mayor / peso máximo por soporte): VERIFICAR con el peso real.
- **Transición** de la boca al primer tramo (p. ej. 305x265 a Ø250): casilla *AccTransicion*, sin marcar.
  Sale solo si boca y conducto no coinciden; largo con 15° por cara y 150 mm mínimo (criterio RedAire,
  VERIFICAR). Se dibuja, retira la caja y va al BC3 (ud, sin precio).
- Ningún catálogo da la ΔP de los accesorios: no se suma al cálculo (aviso); ponla como *Pérdida adicional*
  si la conoces.
- Se dibujan con el ventilador, salen en el BC3 (RA5, ud, sin precio) y en el IFC (propiedad *Accesorios*).
- TD-SILENT ECOWATT y TD-160/100 N: su catálogo no trae accesorios de montaje. Los eléctricos
  (reguladores, conmutadores, sondas) no se ponen: no van asignados por modelo.

## BIM e IFC

1. **RedAire → Generar modelo BIM**: crea un grupo **«BIM · circuito»** por red con un componente BIM por tramo (IfcDuctSegment), codo o reducción (IfcDuctFitting), rejilla o difusor (IfcAirTerminal) y ventilador (IfcFan); los recuperadores van en «BIM · Equipos» (IfcAirToAirHeatRecovery). Cada uno lleva sus datos de cálculo (ver «Datos de cálculo en el IFC»). Se regenera entero cada vez: no lo edites a mano, cambia la red y vuelve a generarlo.
2. **RedAire → Exportar IFC…**: IFC4 con un **IfcDistributionSystem por circuito** (impulsión, retorno, admisión: VENTILATION; extracción y expulsión: EXHAUST) y el tipo predefinido de cada pieza (codo BEND, reducción TRANSITION, rejilla GRILLE, difusor DIFFUSER, persiana LOUVRE…). El recuperador pertenece a sus cuatro sistemas. Cada elemento lleva además su código de la **clasificación GuBIMClass v1.2** (p. ej. 50.30.40.20 conductos de extracción, 50.30.50.50 rejillas, 50.30.10.80 ventiladores).

Cada elemento va en su **planta** (IfcBuildingStorey, la propiedad *Planta* de la red) y lleva
también datos estándar que leen otros programas: longitud y sección de los tramos, caudal de las
rejillas (Pset_AirTerminalOccurrence) y fabricante y modelo de terminales y equipos de catálogo.
Lo que debe llevar el IFC está en `docs/ids/redaire.ids` (IDS 1.0): puedes comprobarlo con
Bonsai, usBIM.IDS o ifctester, y validar el fichero en https://validate.buildingsmart.org.

Cada elemento lleva sus **puertos IFC** (IfcDistributionPort) en sus bocas, con el sentido del aire, y están **conectados** entre sí (IfcRelConnectsPorts): tramo → codo → reducción → tramo, tronco → te → ramales, tramo → rejilla, ventilador o recuperador → primer tramo. Así los programas BIM reconocen la red como un sistema continuo (recorrer, seleccionar el circuito, comprobar conexiones). Las derivaciones son ahora una pieza propia, la **te**, con la longitud de la UNE 100717 (Ø del ramal + 0,10 m).

Ábrelo en un visor (BIMvision, Navisworks, Revit) para coordinar con arquitectura y estructura.

### Coordenadas

Si alguna planta tiene como plano un IFC de arquitectura, el IFC que sale lleva sus mismas coordenadas: colocación y nombre del
emplazamiento (IfcSite), norte (TrueNorth) y georreferenciación (IfcMapConversion e IfcProjectedCRS) si la trae. En FreeCAD se
trabaja junto al origen. Si una planta se ha movido respecto a las demás del mismo archivo, al exportar dice cuál y cuánto. Sin
ningún plano IFC, el modelo sale con el origen del dibujo.

### Datos de cálculo en el IFC

Al pinchar un elemento en el visor salen dos conjuntos de propiedades, con las mismas cifras que el informe de cálculo:

- **RedAire_Calculo**, los de ese elemento:
  - Tramo: caudal, velocidad y su límite, fricción por metro, ΔP de fricción, de accesorios, del tramo y acumulada desde
    el equipo, sección, diámetro equivalente, longitud, nudos, rejillas a las que sirve y qué accesorios carga.
  - Codo, reducción, compuerta: caudal, velocidad, K, ΔP y la fuente de la K. En una te, una K y una ΔP por camino
    (paso recto y ramales). La reducción que sigue a una te dice en *DP_contada_en* qué camino la incluye.
  - Rejilla o difusor: caudal, ΔP propia, ΔP de los conductos hasta ella, ΔP total, exceso a regular, LwA, alcance y recorrido.
    Los cuellos que no se dibujan (rejilla sobre la cara del conducto) van aquí: *Tramo* y *DP_ultimo_tramo_Pa*.
  - Ventilador: caudal, ΔP requerida, punto de trabajo, potencia y ruido.
- **RedAire_Circuito**, los totales de la red: caudal, ΔP del camino crítico, terminal crítico, ΔP requerida al ventilador,
  velocidad mayor, longitud, estado del cálculo y avisos. Está en el IfcDistributionSystem y en todos sus elementos, para que
  se vea aunque el visor no enseñe los sistemas. El recuperador no lo lleva, porque está en varios circuitos.

La unidad va al final del nombre (*Caudal_m3h*, *DP_tramo_Pa*). **Camino_critico = sí** marca los elementos del recorrido más
desfavorable: con un filtro por esa propiedad se ve entero. Lo que no se ha podido calcular dice **PENDIENTE**, nunca 0.

Los datos que tienen sitio en el estándar IFC4 van también en él, en unidades del SI: caudal y velocidad en cada boca
(Pset_DistributionPortTypeDuct), forma, medidas y clase de presión del tramo (Pset_DuctSegmentTypeCommon), caudal y ΔP de
compuertas y ventiladores (Pset_DamperTypeCommon, Pset_FanTypeCommon) y alcance de rejillas (Pset_AirTerminalTypeCommon). IFC4
no tiene propiedad normalizada para la ΔP de un tramo ni de una pieza: esas solo van en RedAire_Calculo.

Los datos son los del último **Generar modelo BIM**: si cambias la red, vuelve a generarlo antes de exportar.

## Pérdida de carga adicional y compuertas

Botón *Pérdida adicional / compuerta*: pincha un punto de la ruta, elige el **tipo** y da los Pa
**de catálogo** (batería, filtro, silenciador… o una compuerta). Cuenta para todo lo que queda
aguas abajo de ese punto y sale en la pestaña *Piezas* como "adicional".

Botón *Silenciador circular*: silenciador de catálogo **S&P SIL-CZ / SIL-CZO** (Ø 400-1250, L = 1, 1,5 o 2·D).
Su ΔP se interpola (log-log) en la ficha al caudal del tramo; por debajo del primer punto, ∝ Q²; por encima del
último, fuera de catálogo (aviso). La ficha no da ΔP distinta por longitud (VERIFICAR con S&P).

Si el tipo es una **compuerta** (regulación, motorizada, cortafuegos, cortahumos, antirretorno):

- la ΔP es la del **catálogo**; en las de **regulación y motorizadas** puedes elegir que la calcule
  RedAire con **SMACNA 1990 Tabla 14-18** (mariposa, mariposa de perfil aerodinámico, lamas
  paralelas u opuestas) dando el ángulo de cierre (0° = abierta) y el nº de lamas;
- se dibuja en el conducto, con el largo de catálogo que des (0 = 200 mm de dibujo);
- va al modelo BIM/IFC como **IfcDamper** con su tipo (FIREDAMPER, BALANCINGDAMPER…);
- sale en el BC3, capítulo **RA6 Compuertas**, por unidades y sección.

Ponla en un tramo recto: en un codo o una reducción no se dibuja (te avisa).

## Criterio acústico (velocidad máxima según el ruido de la sala)

En la red, *CriterioNC* (NC/RC de la sala: 25, 35, 45…; 0 = sin criterio) y *UbicacionConducto*
(patinillo o sobre falso techo de placa, sobre techo registrable, o visto en el local). RedAire
limita la velocidad de cada tramo con la tabla 3-1 de la guía ASHRAE de conductos (2019):
troncal (el camino de más caudal desde el equipo) el valor de la tabla, ramales el 80 % y
ramales finales a las rejillas el 50 %; distinta para rectangular (y oval, por seguridad) y
circular. NC intermedio: fila inferior (más restrictiva). Manda el menor entre este límite y
las velocidades máximas de la red. El informe dice en cada tramo qué límite se ha usado.

## Medidas fijas (Dimensionar / Actualizar resultados)

- *Calcular* dimensiona todos los tramos salvo los de medida fija.
- En la pestaña *Tramos*, doble clic en **Sección** y escribe la medida (Ø315, 400x200, 600 oval 250) para fijar ese tramo; vacío = vuelve a automática. La columna *Medida fija* lo indica.
- *Actualizar resultados (sin redimensionar)* o el botón *Fijar medidas*: fija las medidas actuales de todos los tramos y recalcula solo pérdidas.
- *Dimensionar todo de nuevo*: libera todas las medidas fijadas.

## Piezas especiales

Se generan solas en cada cálculo, como en EasyDuct: codos, reducciones y derivaciones según la geometría, con su K de SMACNA Duct Design (1990). La pestaña *Piezas* indica la tabla de cada K.

## Estado del cálculo

- **VALIDADO**: todo sale de tablas y catálogos dentro de rango.
- **COMPLETO NO VALIDADO**: hay algún coeficiente genérico, fuera de rango o extrapolado (ver *Fuente*).
- **INCOMPLETO**: falta algún dato (PENDIENTE). No se inventa ningún valor.

## Resultados

Pestañas *Resumen, Tramos, Piezas, Terminales, Mediciones y Piezas UNE*. *Exportar CSV* (separador `;`, para Excel).

**Mediciones BC3…** (en el panel o en el menú RedAire): guarda un BC3 para Presto con capítulos de conductos rectangulares (m², UNE 100716, por material y espesor), circulares y ovales (ml, UNE 100717, por medida), rejillas, difusores, bocas y difusores lineales (ud, por modelo y medida), cuelgues y **equipos** (ud, sin precio: ventiladores y cajas de catálogo, recuperadores y fancoils, con su punto de trabajo en el texto). Una línea de medición por pieza, con su tramo.

**Precios en el BC3** (tarifa MetalAir 2026 por defecto): el conducto circular galvanizado, las compuertas de regulación circulares y las abrazaderas de los cuelgues salen con el recurso del fabricante a **PVP de tarifa** y el **descuento como factor** de la descomposición (factor 0,60 = 40 %), visible y recalculable en Presto. El descuento se pone en la configuración: `"tarifa": {"archivo": "metalair_2026", "descuento_pct": 40}`; con `"archivo": ""` el BC3 sale sin precios. Rectangular, oval, inox, terminales y equipos van sin precio. El ml de circular medido por UNE 100717 se valora a precio de tubo (los codos y tes ya están convertidos en metros). Varilla y anclaje de cuelgues: valorar aparte.

Normativa: UNE-EN 1505/1506 (medidas), SMACNA Duct Design 1990 (pérdidas), SMACNA DCS 2005 (espesores y cuelgues), UNE 100716/100717 (medición), UNE-EN 1507/12237 (estanquidad).

## Actualizar

*RedAire → Buscar actualizaciones* consulta la versión de RedIFC publicada en GitHub y, si hay una nueva, la descarga e instala (guarda antes una copia de la versión actual). Después reinicia FreeCAD.

No hace falta token: el repositorio es público. Solo si fuera privado pediría una vez un token de GitHub de solo lectura (*Settings → Developer settings → Fine-grained tokens*, repositorio *redifc*, permiso *Contents: Read-only*). Se guarda en las preferencias de FreeCAD.

Si instalaste RedIFC clonando el repositorio con git, actualiza con *git pull* o GitHub Desktop.
