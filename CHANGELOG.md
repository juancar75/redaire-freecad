# Cambios de RedIFC (RedAire y RedAgua)

## Sin publicar

- **PCI con BIE en RedAgua, en pruebas** (Juancar: «Vamos con la primera»): coloca las BIE, traza la tubería y calcula.
  - Saca el sector del plano, o se marcan sus esquinas; el técnico dice qué puertas son salida, y propone las BIE. Lo que
    no se cubre sale en rojo, medido andando y sin atravesar paredes.
  - Traza la tubería desde el cuarto de bombas por los puntos que se pidan, y avisa de los choques con los conductos.
  - Calcula con EPANET 2.2 (incluido, sin instalar nada) todas las parejas de BIE y cada una sola, y elige la bomba más
    pequeña que cumple entre las EBARA EVMS; se puede escribir la curva de otra. Comprueba depósito y aspiración.
  - Falta: extintores, medición y BC3, láminas propias, memoria e IFC. En FreeCAD para Windows está sin probar.
  - Las BIE, su tubería y el grupo salen también en el plano conjunto.
  - Lee los sectores de «Sectores de incendio» si están hechos, y «Compuertas cortafuegos» avisa de dónde cruza un sector la tubería de las BIE.

## 0.193.0 — 2027-01-02

- **Sectores de incendio posibles** (Juancar: «que me ubicara los sectores de incendio posibles»): botón nuevo «Sectores de
  incendio», con su paso en Pasos. Propone desde los recintos, puertas y plazas del plano los sectores, los locales de riesgo
  especial, las escaleras y los vestíbulos, con su EI (CTE DB-SI, SI 1 y SI 3). Es una propuesta que valida el técnico.
  - Pregunta lo que el plano no dice: datos del edificio, cuartos sin rótulo, si un cuarto que el DB-SI no clasifica (bombas,
    telecomunicaciones, extractores) va dentro del sector o aparte y con qué EI, y qué hay tras las puertas que no reconoce. Lo que
    no se contesta queda en *Dudas*.
  - Las paredes con EI cuentan como muros de sector en «Sectorización: compuertas cortafuegos»; van al DXF (RA_SECTORES) y al IFC
    (IfcSpatialZone FIRESAFETY, juntas por sector en un IfcZone).
- **Sectorización**: mira también las tuberías de RedAgua (suelo radiante, bomba de calor y fancoils; sin compuerta, exentas hasta 50 cm² con su aislamiento) y un conducto que cruza una pared
  dibujada con sus dos caras cuenta un solo paso.

## 0.192.0 — 2027-01-02

- **Plano conjunto con la arquitectura en gris** (Juancar: «si los planos de arquitectura vienen con colores, ¿los puedo poner en
  un color apagado para que las instalaciones se vean?»): botón nuevo en Documentos y en RedAgua.
  - Por cada planta, un DXF y un PDF: el plano de arquitectura en gris, venga de DXF, DWG, PDF o IFC, y encima las instalaciones
    de todos los bancos, cada sistema en su color y con leyenda.
  - Se eligen plantas, sistemas, colores, tono de gris, papel y escala. Dos sistemas nunca salen con el mismo color de fábrica.
  - El archivo del arquitecto no se modifica.
  - De RedAgua salen por separado suelo radiante, colectores, mandos, red general, agua caliente y fría, fancoils, desagües y máquinas.

## 0.191.0 — 2027-01-02

- **Los IFC de Revit, ArchiCAD y otros programas caen en su sitio** (Juancar: «había conflicto entre ArchiCAD, Revit y otros»).
  Cada uno guarda el origen y el norte a su manera, y el mismo edificio podía llegar junto al origen en un archivo y a cientos
  de kilómetros, y girado, en otro.
  - Al cargar el primer IFC se pone junto al origen y sin girar; los siguientes, encima del que ya hay, por sus coordenadas
    reales, por las del archivo o por el origen de proyecto. Dice por cuál ha sido.
  - Avisa si dos archivos no cuadran: por posición, por cotas o porque los pilares no caen unos sobre otros.
  - Al exportar, el IFC de RedIFC lleva las mismas coordenadas, norte y emplazamiento que el de arquitectura: se abren uno
    sobre otro. Vale para los conductos de RedAire y para el agua de RedAgua. Si no puede ser, lo dice.
- Corregido: las vigas, pilares y locales que salen del IFC no seguían a su plano si estaba desplazado o girado, o si se movía
  después. Ahora van siempre con él.
- Los planos IFC ya cargados en proyectos anteriores se quedan donde estaban.

## 0.190.0 — 2027-01-02

- **Alinear solas las plantas** (Juancar: «si yo te doy 3 DXF, uno de cada planta, ¿cómo sabes el origen?»): botón nuevo
  en el panel Plantas, la barra Edificio y Pasos; vale igual desde RedAire y desde RedAgua.
  - Busca los pilares que se repiten en los planos y dice cómo cuadrar cada planta con la de referencia, aunque un plano
    venga desplazado, girado o en otras unidades. Comprueba con ascensores, escaleras y patinillos, que ahora reconoce.
  - Enseña las plantas superpuestas, cuántos pilares coinciden y la separación en milímetros. Nada se mueve hasta que el
    técnico acepta, y se deshace con un solo Ctrl+Z.
  - Si hay dos colocaciones casi iguales, pocos pilares o los ascensores no dicen lo mismo que los pilares, lo avisa y
    pregunta: se elige en la tabla o se marca el mismo punto en los dos planos.
  - El asistente de plantas lo abre al terminar si los planos no cuadran entre sí.

## 0.189.0 — 2027-01-02

**RedAgua: suelo radiante, bomba de calor y fancoils para refrescar, los tres «en pruebas».** Solo se han probado con viviendas inventadas: revisa el
resultado antes de usarlo en una obra. RedAire y los proyectos que ya tienes no cambian.


- **Fancoils para refrescar** (Juancar: «Qué más cosas necesitas si quisieses poner un fancoil»). Botón nuevo, después de la bomba de calor: con la
  carga de verano de cada sala elige los fancoils (Panasonic de pared), los cuelga en el tabique que tiene desagüe al otro lado, traza su agua fría con la misma
  bomba de calor y una válvula que cambia de suelo a fancoils, los condensados y los mandos por cable. Calcula caudal, pérdida, máquina en frío y aislamiento (RITE y
  condensación por la UNE-EN ISO 12241). Marca, tipo, modelo, tabique y salas se cambian en su cuadro. Dos láminas, DXF, tablas, capítulo en el BC3, memoria
  (MC31 a MC37) e IFC, con los mismos códigos. Solo de pared por ahora. Prueba en FreeCAD real: `fancoil_real.py`.
- **Clasificación GuBIMClass v1.2 en el IFC del agua**, con el mismo mecanismo que los conductos. Cada pieza dice si su entrada es exacta o, si la tabla no la tiene, el
  criterio usado (`redagua/core/clasificacion.py`).
- **Memoria de cálculo** (Juancar: «Todo tiene que estar documentado y todos los cálculos también»): PDF y CSV con cada cálculo del suelo radiante, la bomba de
  calor y el agua caliente: norma y apartado, datos, supuestos, resultado, exigencia y si cumple, con los códigos del plano. El IFC lleva lo mismo en cada pieza
  (grupos `RedAgua_MCnn`) y la memoria como documento del proyecto, y al exportar se relee y se coteja (`redagua/core/memoria.py`).
- **Primer ambiente de RedAgua con herramientas: Suelo radiante** (Juancar: «poder dibujar las espirales en FreeCAD y los
  colectores con todos los puertos»).
  El cálculo está cotejado con la UNE-EN 1264, partes 2, 3 y 4 (2022).
  - Colector con dos clics y todos sus puertos; muebles y duchas sin tubo; espiral pinchando dentro de la sala y en su puerta,
    con la ida y el retorno hasta el colector sin cruces. Todo se rehace al cambiar el paso o mover un mueble.
  - Impulsión, caudal, temperatura del suelo, pérdida de carga y equilibrado por circuito. La pérdida (tubo y curvas) la
    calcula «fluids» 1.3.1 (MIT), incluida en `redagua/terceros`. Faltan las válvulas del colector.
  - Mediciones: materiales con referencia de fabricante (Orkli 2022; Uponor, en parte), reparto de los circuitos en rollos
    comerciales sin empalmes, CSV y BC3 sin precios.
  - IFC4 con cada circuito como un solo tubo conectado al colector, y los datos del cálculo en `RedAgua_Calculo` y
    `RedAgua_Circuito`.
  - «Del plano y las cargas, todo» (Juancar: «si ves un plano de arquitectura y te doy las cargas te encargas de todo»): lee
    salas, puertas, ventanas y muebles fijos, casa la lista de cargas (Excel o CSV) por nombre, propone colector, paso y
    entradas, y pregunta solo lo que falta. Entrega la lámina en PDF y DXF, el DXF sobre el plano de arquitectura, la tabla
    de circuitos, los materiales, el BC3 y el IFC en una carpeta.
  - **Todo identificado** (Juancar: «que se identifiquen todos los circuitos», «todo tiene que tener un reflejo de IFC»): circuito,
    zona, colector, termostato, cable, cabezal, válvula, puerto, panel, banda y mortero llevan código (C1.03, Z1.02, T1.02…), el
    mismo en FreeCAD, planos, DXF, tablas, medición, BC3 e IFC. Todo sale de `redagua/core/suelo_inventario.py`.
  - Varios colectores, todos con la misma impulsión (la del que más pide; sin mezcla por colector). Un termostato por sala, por cable o por radio, con su canal en la caja de conexiones del
    colector y los metros de cable; se mueven con el botón «Mover un termostato».
  - Puertos de colector, tubos y caja con código, sentido y a qué van unidos; los libres se avisan.
  - DXF con bloques, atributos y una capa por colector y tipo; plano del panel aislante y esquema de conexiones por colector.
  - IFC con salas, zonas, circuitos, control, puertos conectados y cantidades. Al exportar se relee y se coteja con la medición.
  - Medición: cada material dice cómo se ha medido. La UNE-EN 1264 no fija un criterio, así que consta como criterio propio.
  - **Accesorios, los que corresponden** (Juancar: «¿no se representan los codos, grapas, banda perimetral, etc.?»): banda perimetral a
    la vista y sin los huecos con junta, armario con su marco, llaves de corte, curvas guía, racores, fundas y juntas de movimiento
    (UNE-EN 1264-4; son una propuesta para quien proyecta el edificio). En FreeCAD, planos, DXF, medición, BC3 e IFC, con referencia
    de Uponor. Plano de juntas y sección del suelo. En el BC3, lo pequeño va en el descompuesto de su partida, también la parte
    proporcional de aditivo del mortero. Cada plano dice lo que no lleva y por qué. El pasillo por donde pasan los tubos cuenta en
    panel, banda y mortero. Los tubos de conexión giran a su radio real (80 mm).
  - **Panel: el más barato que cumpla** (Juancar: «El más barato»), contando el tubo que pide y con el
    aislante mínimo de la UNE-EN 1264-4 según lo que haya debajo; con Uponor sale el Klett Autofijación. Se puede elegir otro (Nubos PLUS) y se avisa si no
    llega. El colector más barato de la tarifa es el Vario M. El catálogo lleva el orden, no los precios.
  - **Uponor (Georg Fischer)** (Juancar: «nosotros trabajamos con Uponor» y «todas las tablas de pérdida de carga […] las sacamos de
    Uponor»): catálogo completo con tubo, colector Vario M con sus medidas, panel Nubos PLUS y sus pasos, Smatrix por cable,
    zócalo y aditivo. La pérdida del tubo sale de su gráfica y la del colector, de sus kvs; `fluids` queda para las curvas y como
    contraste. Orkli sigue como segunda opción.
  - Probado en FreeCAD real con dos viviendas inventadas (`suelo_real.py` y `suelo_auto_real.py`).
  - **Criterio de diseño del fabricante**: si el tubo de un circuito pierde más de lo que recomienda el fabricante (Uponor, 250 mbar),
    la sala lleva un circuito más. Se avisa como criterio suyo, no como fallo de norma.
  - **Bornes y módulo de la caja**: cada cabezal con su borne (01a, 01b, 02a…), sin partir un canal doble entre dos salas. Si no caben,
    se añade el módulo que amplía la caja (Uponor, M-242) en el plano, el DXF, la medición, el BC3 y el IFC.
  - **Bomba de calor, ACS y red general** (Juancar: «¿Y la bomba de calor?»; el ACS, con la misma máquina). Botón nuevo con dos clics: unidad
    interior y exterior. Elige la potencia con el calor que lleva el agua del suelo, no con la suma de las salas, más el ACS del CTE DB-HE; traza
    la ida y el retorno hasta cada colector y calcula diámetro, pérdida, aislamiento (RITE), agua, vaso (UNE 100155) y bomba. Panasonic T-CAP serie M
    y tubo Uponor. Tres láminas (planta, detalle y esquema de principio), DXF, tablas, capítulo propio en el BC3 e IFC, con los mismos códigos. Lo
    que el fabricante no publica sale PENDIENTE. Prueba en FreeCAD real: `generador_real.py`.
  - **Depósito y tubo de ACS por norma** (Juancar subió las dos). UNE-EN 12831-3: el depósito se comprueba minuto a minuto, con el perfil L del Reglamento
    (UE) 814/2013 y los litros del CTE, y de ahí salen las horas de máquina; la bomba de calor se elige sumando horas de suelo y de ACS. UNE 149201: caudal
    de cálculo, velocidad y pérdida de cada tramo. Propiedades nuevas: temperatura del ACS, altura de la sonda y aparatos de cada local.
  - **Vaso y seguridad de la calefacción por la UNE-EN 12828** (también de Juancar), junto a la UNE 100155 y al fabricante: manda la que pide más. Fuera la llave
    de la vuelta a la unidad exterior: dejaba la resistencia de apoyo sin válvula de seguridad si se cerraba.
  - **Retorno de ACS** (CTE DB-HS 4) cuando algún grifo queda a 15 m o más de tubo del depósito: ida por el pasillo con una te en cada baño y en la cocina,
    retorno, bomba con su cable, retención y llaves; lo que pierde el anillo cuenta al elegir la máquina.

## 0.188.0 — 2026-12-31

- **Todos los datos del cálculo en el IFC** (Juancar: «hacer el IFC con los datos de los circuitos, pérdida de carga,
  caudal, etc., todos los datos del cálculo»). Al pinchar un elemento en el visor se ven los mismos datos que en el informe:
  - Tramos: ΔP de fricción, de accesorios y acumulada, límite de velocidad, nudos, si es del camino crítico y qué accesorios
    carga. Piezas: caudal y velocidad por camino. Rejillas: ΔP hasta ella, alcance y recorrido.
  - Conjunto nuevo *RedAire_Circuito* con los totales de la red (caudal, ΔP crítica, terminal crítico, ΔP requerida…), en el
    sistema y en todos sus elementos.
  - Datos estándar IFC4: caudal y velocidad en cada boca, medidas y clase de presión del tramo, caudal y presión de compuertas y
    ventiladores; y las unidades de caudal, presión y velocidad, que faltaban.
- Corregido: los números iban con 4 cifras (12 345 m³/h salía 12 340).
- Corregido: con varias reducciones en un nudo, todas llevaban los datos de la primera.

## 0.187.0 — 2026-12-31

- **El conjunto se llama RedIFC** (Juancar: «dentro de RedIFC estaría RedAire y dentro diferentes ambientes»). RedIFC es lo
  que se instala y se actualiza; dentro van los bancos RedAire y RedAgua, cada uno con sus ambientes.
  - Cambian el instalador (`Instalar_RedIFC.exe`), los avisos de versión nueva, los títulos de inicio, la ayuda y la
    presentación.
  - No cambian los nombres de los bancos ni nada de lo que se guarda: los proyectos se abren igual, se conservan las
    preferencias y se sustituye la instalación anterior (carpeta `Mod/RedAire`) sin duplicarla.
  - El repositorio de GitHub pasa a ser `juancar75/redifc`. Las versiones ya instaladas siguen encontrando las nuevas desde el
    nombre antiguo; no hay que crear nunca otro repositorio llamado `redaire-freecad`.
- **RedGas, apartado** (Juancar: «no creo que lo vaya a utilizar»): ya no sale en el desplegable de bancos. Su código sigue
  en `redgas/` y vuelve con `VISIBLE = True`.

## 0.186.0 — 2026-12-31

- **Medición de CLIMAVER según la UNE 92315:2022** (Juancar: «Hay que medir según UNE»). Cambia los m² de todas las redes
  de fibra (needs-engineering-review):
  - Injertos y tes (3.4, fig. 5): L2 va hasta la cara exterior opuesta del principal. Antes se descontaba medio lado; ahora
    se suma. En bajadas y subidas el lado es el alto del principal, no el ancho. En la te en T se alarga el que llega.
  - Reducciones (3.3, fig. 4): sección mayor en todo su largo, también tras una te, y nunca más largas que su tramo.
  - Finales de conducto pasada la última rejilla (3.1): se dibujaban y se medían como cero. También en el aislamiento
    exterior de la chapa.
  - Ya no se suman la tapa ni la cara a 45° del zapato: la norma no da fórmula para ellas.
- **Zapato en retorno, extracción y admisión**: lleva la te convergente de SMACNA. Antes usaba la tabla del bisel del manual
  CLIMAVER, que es de aire que se reparte, y la presión salía baja.

## 0.185.1 — 2026-12-30

- Corregido: en el ambiente Gimnasios el panel «Pasos» fallaba al abrirse desde la 0.185.0. «Locales del plano» y «Trazar
  local» se marcan ahora como hechos en Pasos.

## 0.185.0 — 2026-12-30

- **Trazar un local diciéndolo** (Juancar: «No tengo que pintar nada»): botón *Trazar local* (barra Gimnasio) y herramienta del
  asistente Claude. Se dice la pared de la impulsión, la del retorno, la máquina y la altura; RedAire dibuja los conductos
  por el perímetro, pone las rejillas soplando hacia dentro, reparte y calcula. El clima, del centro a las paredes.
  - Las paredes se nombran por el local que tienen al otro lado, «fachada», «ventanas», el lado del plano o su número.
  - Máquina nueva: elige la versión de bocas (LH/RH) que menos cruza. Lo que falta se pregunta; lo supuesto se dice.
  - Repetir la orden sustituye lo trazado en ese local; lo dibujado a mano no se toca.
  - Avisa si toca una viga o cercha del modelo, pero no la esquiva. Una máquina por local; sin toma ni expulsión.
- **Locales del plano** (Juancar: «que se reconozcan los locales, paredes, alturas, vigas, cerchas, ventanas»): lee el DXF, DWG o
  PDF y propone todas las salas, también las abiertas entre sí (cierra pasos de hasta 10 m), con ventanas, vigas y cerchas. La
  altura libre y la altura bajo vigas se preguntan.
- **Imagen del local** (PNG o JPG), en planta o en 3D, desde el asistente.
- Capas de vigas y cerchas en «Reconocer plano».
- La red que sale de una boca de recuperador toma ese equipo como origen: ya no avisa de «único extremo libre» y admite el
  conducto que sigue hasta su tapa.
- CLIMAVER, tramo recto a la salida del equipo: suma los tramos que siguen rectos con la misma sección (antes solo el primero).

## 0.184.0 — 2026-12-29

- **Ambiente de gimnasios** (Juancar: «vamos a crear un ambiente de Gimnasios»): amplía «Climatización de gimnasios», que
  solo contaba 8 l/s por persona. Barra «Gimnasio», Pasos propios y dos botones:
  - *Datos del gimnasio*: tipo de cada sala (once tipos), personas, carga térmica, aire entre salas, municipio y
    distancias de las expulsiones a las ventanas. Aire exterior: el mayor entre 8 l/s·persona y el del CO2 de la
    actividad (RITE IT 1.1.4.2.3); servicio, 2 l/s·m² (IT 1.1.4.2.5). Met y m²/persona: HIPÓTESIS, configurables.
  - *Comprobar gimnasio*: informe por sala (aire, equilibrio, trazado) y del conjunto (cruces, bocas, codos que no se
    pueden fabricar, salidas de aire). Salidas: ordenanza de Torrejón de Ardoz; otros municipios, PENDIENTE.
  - «Caudal por local» reparte también el retorno (lo que entra es lo que sale) y separa ventilación y clima.
- **Recuperadores S&P CADB/T-HE-D PRO-REG** horizontales, 04 a 60, con sus curvas, medidas y **versión de bocas LH/RH**
  (propiedad VersionBocas y cuadro del recuperador). Sin cargar: 33HP, 100, verticales y curva con F9.
- **Varios recuperadores, o recuperador y fancoil, en el mismo circuito**: antes una sola red automática recogía todos los
  conductos de impulsión y daba error; ahora cada boca tiene su red y cada recuperador se enlaza con las suyas.
- **Rejilla de techo con su cuello a lo largo del conducto**: el cuello vertical de una rejilla de catálogo salía cruzado
  (lado largo a través del conducto). Ahora va como la rejilla, en 3D, medición y zapato. Cambia la medición y el
  coeficiente de esos cuellos en CLIMAVER en todos los ambientes (needs-engineering-review).
- **Sin registros junto a rejillas** (Juancar: se quita la rejilla para inspeccionar): propiedad RegistroLejosRejilla, en
  2,5 m en gimnasios y apagada en el resto.

## 0.183.0 — 2026-12-25

- **RedAgua y RedGas, bancos propios** (Juancar: «RedAire y los ambientes comentados, y otro programa RedAgua y
  RedGas»; «déjalos estructurados nada más, se deben ver en el desplegable»): salen en el desplegable de bancos de
  FreeCAD junto a RedAire Conductos. Solo la estructura, sin herramientas. Al entrar en RedAgua se elige el ambiente: clima,
  fontanería o PCI; en RedGas, refrigeración o combustible (Juancar). Se guarda en el proyecto y se cambia con *Inicio*.
  Se instalan y actualizan con RedAire.
- **Un solo proyecto para los tres** (Juancar: «que puedan utilizar los mismos planos de base y que se mantenga lo
  dibujado», «solo en cada ambiente se puede modificar lo de ese ambiente»): plantas, planos y estructura son comunes; lo
  de otro banco se ve pero no se deja seleccionar, así que no se borra, mueve ni cambia por error. Las líneas de RedAgua y
  RedGas no se toman como eje de conducto.
- **Fuera el desplegable «Red de aire / Tuberías de agua / Tuberías de gas»** de la barra de RedAire (y el menú
  RedAire → Perfil): agua y gas estaban vacíos ahí. Quien lo tuviera en agua o gas vuelve a ver las barras de aire. La
  barra «Perfil» se llama ahora «Inicio». Los proyectos guardados no cambian.

## 0.181.1 — 2026-12-20

- **«Nuevo proyecto…» activo sin documento** (Juancar: «prueba el ambiente garaje en FreeCAD»): con FreeCAD recién
  abierto, sin ningún documento, el botón salía en gris y no se podía empezar desde el menú «RedAire Conductos».
- **El tramo sube de alto para que quepa la rejilla** (Juancar eligió «Subir el alto del tramo»): una rejilla
  lateral de medida fija más alta que su conducto (con marco + 50 mm, criterio RedAire) ya no deja el cálculo con
  aviso: el tramo donde va y el que sigue suben al lado comercial que la cabe. «Repartir caudal» ya no alarga la
  rejilla (salían 1700x100): pone la más baja de su fila y el cálculo sube el tramo. Cambia resultados de cálculo
  en tramos finales con rejillas bajas (needs-engineering-review).
- **Detectores de CO, centrales, paneles, cuadros, silenciadores y piezas especiales en su sitio**: su forma se
  hacía en coordenadas absolutas y FreeCAD le sumaba su posición: salían al doble de distancia del origen (fuera
  del garaje en la vista y en el IFC). Ahora la forma va en local con su posición, como los ventiladores.
- Prueba nueva con FreeCAD real y clics de verdad en la CI (``garaje_menu``): desde el menú, Garaje → Proyecto
  nuevo, asistente de plantas con el DXF, reconocer plano, contar plazas, zona pinchando dentro, dos extractores en
  la sala de ventiladores del plano (sala-plenum propuesta al colocarlos), rejillas propuestas, admisión natural,
  CO, cuadro, Repartir, revisión y detalle DXF de la sala, vertical a cubierta, salida del aire, Voronoi, CTE y toda
  la documentación. Plano inventado ``planos_sinteticos.garaje_con_sala``.

## 0.181.0 — 2026-12-20

- **Embocadura del fancoil y te en fibra** (Juancar: oficina de 20 m² con un fancoil, dos difusores de 16 ranuras
  y conducto de fibra, «haz el enviquillado del fancoil y la te»):
  - El fancoil de catálogo se dibuja (ancho × fondo × alto del catálogo) detrás de su boca.
  - **Embocadura a máquina** (solver._machine_mouth): de la boca de impulsión al primer tramo, reducción a dos
    caras del manual de montaje CLIMAVER (2.5.2) con cada cara a 15° como máximo (3.1). ΔP con la tabla de
    transiciones de SMACNA sumada a la que pide el fancoil; medición UNE 92315 (CLIMAVER) o UNE 100716 (chapa);
    BC3 con el perfil PERFIVER H del perímetro de la boca (3.1); IFC como TRANSITION «Embocadura a máquina».
    La boca sale de la propiedad nueva BocaImpulsion; sin ella, la cara del aparato como HIPÓTESIS (el catálogo
    Daikin cargado no trae la boca). Aviso si el tramo recto tras la embocadura es menor que 1,5 veces el lado
    mayor de la boca (recomendación del manual 3.1).
  - **Te al final del principal en CLIMAVER**: cada ramal sale con su zapato (como con paso recto) y el principal
    sigue pasado el último zapato y acaba en tapa (medida por UNE 92315; el largo es criterio RedAire).
  - **Sin registro automático a la salida del fancoil**: el registro «salida del equipo» era una lectura de
    RedAire del 4.3 de la UNE-EN 12097 (que habla de compuertas, baterías, filtros, recuperadores y atenuadores);
    en el fancoil la batería y el filtro se registran por el propio aparato. Con ventiladores y recuperadores
    sigue igual. Los registros del 4.4 (cambios de sección y dirección, 7,5 m) no cambian.

## 0.180.1 — 2026-12-20

- Los **locales climatizados**, las **zonas de garaje** y los **locales de zonas comunes** no se veían en la vista
  (sin view provider, FreeCAD los dejaba sin modo de dibujo). Ahora salen con su color y su icono. Salió al sacar
  el ejemplo de oficina que pidió Juancar.

## 0.180.0 — 2026-12-20

- **Climatización más fácil** (Juancar: «¿este ambiente es fácil de usar?», eligió «1 y 2»):
  - **Flexible a los difusores puesto por defecto** en los ambientes de climatización, con su botón en la barra
    «Trazado climatización» y su paso (opcional) en Pasos.
  - **Local climatizado** y **Caudal por local** (core/clima_locales.py, gui/clima_local.py): cada local saca su
    ocupación del CTE DB-SI (SI 3, tabla 2.1) o la que escribas, el aire exterior del RITE (IDA del uso, IT 1.1.4.2.3
    método A) y el caudal del local (el mayor entre aire exterior y carga térmica, si la escribes), y lo reparte a
    partes iguales en los difusores de impulsión que caen dentro. Pasos nuevos «Dibuja los locales climatizados» y
    «Caudal de cada local en sus difusores». Reparto a partes iguales y redondeo a 10 m³/h: criterio RedAire.

## 0.179.1 — 2026-12-20

- **Las transformaciones entran en la medición** (Juancar: «hazlas entrar en mediciones, para eso tienes las
  UNE»): la transformación excéntrica de cuadrado a redondo tras el zapato y la del final del principal que sigue
  en circular se miden por la UNE 100716 3.13, S = (C + C)·2·L con L = 2,20 (excéntrica; 2,00 concéntrica). En
  CLIMAVER salen en la medición y en el BC3 como chapa galvanizada aunque el resto se mida por la UNE 92315. H es
  el largo de reducción de la configuración (0,30 m), como en el resto de transformaciones.
- BC3: el flexible que sale de chapa (transformación o conducto circular) lleva «Manguito para flexible»; el
  «Manguito corona» queda para el que sale de la tapa de un zapato o del propio conducto CLIMAVER.

## 0.179.0 — 2026-12-19

- **Flexible a la boca del difusor, probado con clics reales** (Juancar: «¿hacemos pruebas con el conducto
  flexible conectando con la boca de un difusor?»). Recorrido nuevo en FreeCAD real (oficina con DF-RA, lineal
  DF-LIT y boca KVE; tests/freecad_real/clics_real.py, REDAIRE_CLICS=flexible_difusor, también en la CI): el
  flexible llega a la boca de cada difusor sin hueco, cálculo, BC3 e IFC. Arreglado lo que salió:
  - La cara de las **bocas** y de los **difusores lineales** quedaba 165-280 mm por debajo de la altura pinchada:
    la bajada ya descuenta su cuello o su plenum (termgeo.face_drop).
  - Aviso del **RITE IT 1.3.4.2.10.3** cuando una curva del flexible tiene radio menor que su Ø (no cabe entre
    los nudos) y cuando el flexible llega **en horizontal** a una boca que mira hacia arriba (lineal, boca,
    difusor sin plenum lateral): falta la curva; baja la cara bajo el conducto.
  - Red **CLIMAVER**: el tramo circular hasta la boca Ø del plenum salía como «helicoidal panel_lana_vidrio» sin
    espesor; ahora es helicoidal de chapa galvanizada, con su espesor y su rozamiento. El injerto de la
    derivación al flexible, en el BC3, es de chapa (antes «helicoidal flexible»).
  - IFC: la curva del flexible sale como «Curva de flexible» (material flexible, radio mínimo del RITE).
  - **Zapato en CLIMAVER** (Juancar: «la derivación no se hace así, tienes que sacar un zapato»): del conducto
    CLIMAVER, el ramal circular al difusor sale con un zapato (salida a 45°), tapa y manguito corona (manual de
    montaje CLIMAVER 3.3, pp. 81-83), no con un injerto de chapa. Se dibuja (zapato de lado Ø + 50 mm, criterio
    RedAire a VERIFICAR, y como mucho del alto del principal; con el manguito), calcula con la K del zapato, se mide por la UNE 92315 y va al BC3 como
    «Manguito corona». En chapa sigue el injerto.
  - **Transformación excéntrica de cuadrado a redondo** (Juancar: «tiene que reducir de cuadrado a circular
    excéntrica y hacer un zapato»): donde el CLIMAVER sigue en circular, con eje centrado, la transformación queda
    con la cara de arriba recta (criterio RedAire: conducto colgado del forjado) y el circular rígido que sigue sube
    (alto − Ø)/2 hasta los flexibles. Con eje guía arriba o abajo, como siempre.
  - Zapato también cuando el Ø del difusor es mayor que el alto del principal (Juancar: «no has hecho la
    excéntrica»): zapato de Ø × alto del principal (no sobresale) y, tras él, transformación excéntrica de cuadrado
    a Ø con la cara de arriba recta; el flexible sale de ella. Igual en toda derivación donde el zapato cuadrado
    con manguito corona (Ø + 50) no cabe en el alto del principal; en el BC3 va «Manguito para flexible».

## 0.178.0 — 2026-12-19

- **RedAire Conductos y elegir el uso al entrar** (Juancar: «que aparezca RedAire Conductos y luego elegir el
  ambiente: garaje, oficinas, gimnasio, colegio, viviendas»): el banco se llama **RedAire Conductos** en el selector
  de FreeCAD. «¿Qué vas a hacer?» pregunta primero el uso (Garaje, Oficinas, Gimnasio, Colegio, Viviendas,
  Residencias) y, si tiene varios proyectos, cuál (garaje nuevo o as-built; viviendas: ventilación HS 3,
  climatización o zonas comunes), con «← Volver». Lista en core/usos.py.
- Ambientes nuevos **Climatización de gimnasios** (IDA 3, 8 l/s·persona) y **Climatización de colegios** (IDA 2,
  12,5 l/s·persona), con las barras y los Pasos de climatización. Cada climatización carga sus reglas: categoría IDA
  (RITE IT 1.1.4.2.2), aire exterior por persona (tabla 1.4.2.1, método A) y ocupación de partida del DB-SI (SI 3,
  tabla 2.1: aulas 1,5 m²/persona, gimnasio con aparatos 5, oficinas 10, alojamiento 20), avisada como estimada.
  Se ven en el aviso al empezar; core/usos.aire_exterior las calcula (aún no hay comprobación por local en
  climatización).

## 0.177.1 — 2026-12-19

- Arreglo: un texto de la sala-plenum usaba comillas anidadas en un f-string, que Python 3.11 no admite (RedAire no
  cargaba con Python 3.11). Comprobado compilando con 3.11.

## 0.177.0 — 2026-12-19

- **Vertical del extractor hasta cubierta en el garaje** (Juancar: «¿tenemos resueltas las verticales?»): el botón
  «Vertical hasta cubierta» ya está en la barra Trazado garaje y en Pasos. Con clic en el extractor, la vertical
  sale de la boca de descarga de su caja (antes salía de la boca de aspiración, atravesando la caja); con cajas en
  paralelo, de un colector que junta sus bocas (dibujado, y en el IFC como pieza de unión). El tramo que cruza la
  caja no roza, no lleva pieza, no se dibuja ni se mide; el codo que sube, sí. Probado con una sala-plenum con dos
  cajas: la red se corta en el muro y la vertical sale del colector.
- Sala-plenum: «n ≥ 1,5» con coma.

## 0.176.0 — 2026-12-19

- **Reconocer el cuarto de extracción** (Juancar: «hay que reconocer el cuarto de extracción», «acompaña al técnico
  en el proceso»): al colocar un extractor o impulsor dentro de un recinto cerrado del plano (hasta 200 m²,
  criterio RedAire), RedAire saca el contorno de los muros y pregunta si es la sala de ventiladores; con rótulos
  del plano como «a plenum» o «extracción forzada» dentro o junto al cuarto, lo dice y propone sala-plenum (y el
  ventilador inmerso). Pide la altura libre y si es sector, como «Sala de ventiladores». As-built: la
  reconstrucción dice qué tramo acaba en «a plenum».

## 0.175.0 — 2026-12-19

- **Sala-plenum, criterio de diseño n** (Juancar: «la velocidad de entrada tiene que ser n veces menor que la
  salida»): la sala tiene la propiedad NEntrada (n = 1,5 por defecto, elegido por Juancar; sustituye a PctEntrada, que valía 100 % = n 1).
  Aviso si el conducto que descarga en la sala no va n veces más lento que la boca del ventilador, con la pérdida de
  la descarga en % de la presión dinámica de la boca (1/n²). Ninguna norma ni guía fija n: es criterio RedAire.
- Si el chorro de entrada apunta a la boca, el aviso dice a qué velocidad le llega (chorro libre, ASHRAE
  Fundamentals cap. 20, K = 6) y qué n haría falta para que llegue con ≤ 25 % de la velocidad de la boca.
- **Ventiladores iguales en paralelo** (propiedad EnParalelo del ventilador, 1 por defecto), como las salas-plenum
  con dos cajas «E-1 (x2)»: cada caja se selecciona a Q/n a la misma presión, la sala-plenum comprueba cada boca con
  Q/n, el BC3 cuenta n ud (ventilador, montaje y accesorios), el cuadro de mando n ventiladores, Comprobar CTE n
  extractores (la salida del aire, una vez). En 3D se dibujan las n cajas una al lado de otra (500 mm libres,
  criterio RedAire; lado con LadoParalelo) y el IFC lleva un IfcFan por caja con Q/n.

## 0.174.0 — 2026-12-19

- **Suelo en pendiente** (barra Garaje y Pasos, opcional): marcas una zona donde el suelo no está a la cota de la
  planta (rampa, zona inclinada), su punto más bajo y el más alto con su altura. Al calcular, RedAire mira el suelo
  bajo cada tramo (cada 25 cm y en el borde de la zona) y **avisa** del tramo bajo el que no queda la altura libre de
  paso de la planta (CTE DB-SUA 2, 1.1), con la zona y su pendiente. Solo avisa: no cambia el conducto (Juancar:
  «lo que quiero es que avises»).
- Ficha KOOLAIR 20-45-H: marco L + 28 × H + 28 comprobado. La serie 20 no da largo máximo (fabrican medidas
  especiales bajo demanda y refuerzan la aleta pasados 490 mm): la medida especial lo dice; el tope de 2 m sigue
  siendo hipótesis de RedAire.

## 0.173.3 — 2026-12-19

- El conducto sigue hasta su tapa pasada la última rejilla (regla de Juancar): la punta sin caudal de hasta 1,5 m
  que sale de un nudo con rejilla lleva la medida del tramo que llega, se dibuja, se mide y va al IFC (sin cambiar
  el cálculo). Así una rejilla cerca del final queda entera sobre la chapa, sin codo ni transformación colgando.

## 0.173.2 — 2026-12-19

- Regla de Juancar: una rejilla de alto H no va en un conducto más bajo (con marco y 50 mm de holgura). Si no cabe,
  **se alarga** con la misma área efectiva, nunca una más pequeña (no cumpliría el barrido): en «Repartir caudal», en
  el cálculo y en el aviso de una rejilla con medida fija (que propone la medida alargada). Si la ficha no tiene esa
  medida, sale como **medida especial** con los datos de la del mismo alto escalados por área, marcada para verificar
  con el fabricante (largo máximo 2 m, hipótesis).

## 0.173.1 — 2026-12-18

- **Rejillas laterales y de abajo puestas con cuello** (imán y «Rejillas a lo largo del conducto») en conducto
  rectangular: se dibujan siempre ENTERAS sobre la chapa de la cara, apoyadas por fuera y centradas en su cuello.
  Antes el cuello salía de la medida del conducto al ponerlas y, si el cálculo lo ensanchaba, la rejilla quedaba
  dentro del conducto. El cuello ya no lleva codo ni embocadura (piezas que no están en la UNE para una rejilla
  sobre la chapa) y la reducción del nudo queda pasada la rejilla.
- **Garaje: las redes nacen rectangulares** (también en climatización con fibra). Antes la red nacía circular y
  solo era rectangular la primera línea dibujada: cuellos, verticales y a veces la red entera salían circulares.
- Rejillas en línea sobre el lateral: apoyadas por fuera de la chapa (antes el marco entraba 30 mm).

## 0.173.0 — 2026-12-18

- **Clasificación GuBIMClass v1.2** en el IFC: cada elemento lleva su código de la tabla oficial de GuBIMCat
  (IfcClassification e IfcClassificationReference). Conductos y piezas según su red (aportación, extracción,
  impulsión, retorno; «Extracción de humos» si su ventilador tiene clase de humos), ventiladores, recuperadores,
  silenciadores, compuertas, difusores, rejillas, detectores, cuadros, vigas y pilares. Las clases y tipos
  predefinidos IFC4 (buildingSMART) siguen como estaban.

## 0.172.2 — 2026-12-18

- Comprobar CTE (garaje): la boca de expulsión de la vertical en cubierta ya no cuenta como abertura de extracción
  del garaje. Antes entraba en la separación entre aberturas y en el recuento, y podía dar una separación falsa
  de más de 10 m.

## 0.172.1 — 2026-12-18

- En los ambientes de climatización (oficinas, residencias, viviendas: también gimnasios, colegios…) las redes nuevas
  nacen con conducto de fibra CLIMAVER y sección rectangular, lo más común en esas obras. Se cambia en la propiedad
  TipoConducto de la red.

## 0.172.0 — 2026-12-18

- Cálculo de fibra (CLIMAVER) con el **Manual de conductos CLIMAVER** de Isover (nov. 2021):
  - **Rozamiento** de CLIMAVER Plus R y Neto como chapa galvanizada: el manual dice que sus pérdidas ensayadas son
    prácticamente las del gráfico de ASHRAE de chapa (Plus R hasta 15 m/s, Neto hasta 10 m/s). Antes se tomaba la
    rugosidad de panel de lana de vidrio de ASHRAE (0,9 mm), que daba más pérdida. Por encima de la velocidad ensayada,
    aviso. El resto de productos (APTA, A2, STAR), sin ensayo publicado, siguen con 0,9 mm.
  - **Derivación de 1 a 2** (te sin paso recto en dos ramales rectangulares): coeficiente de la «Y simétrica de
    sección rectangular» del manual (6.3.1.2). Antes quedaba PENDIENTE porque la te de SMACNA no tiene dato. En chapa se
    usa solo cuando SMACNA no lo tiene.
  - **Zapato**: coeficiente de la «derivación a bisel» de 45° del manual, como hipótesis marcada (el manual no da
    el zapato), sobre la mayor presión dinámica de entrada y ramal.
  - Te, reducciones y demás piezas siguen con los coeficientes de chapa, como dice el manual (6.3.1.2: en Plus R y
    Neto son los de la chapa galvanizada de ASHRAE).

## 0.171.0 — 2026-12-18

- **Ambiente nuevo «As-built de garaje»** (Ambiente del proyecto): para un proyecto de garaje ya hecho. Del DWG de
  cada planta saca los conductos (con su medida, bloqueada) y las rejillas (con su caudal) como red de RedAire de
  verdad: con ella mides chapa (UNE 100716/100717) y rejillas, la calculas tal cual está, compruebas la normativa
  (Comprobar CTE) y el barrido del aire (CFD), y haces modificados con los botones de siempre. Botones nuevos:
  **Capas de la instalación**, **Reconstruir conductos y rejillas**, **Alinear la red con la planta** y
  **Medición de chapa y rejillas**, con su propio panel Pasos.
- Al reconstruir avisa si la red llega en trozos sin unir (en el plano suele faltar cómo se juntan en la sala de
  ventiladores), para que los unas con «Ramal» o pongas un ventilador en cada uno. Las rejillas quedan en la cara del
  conducto, como en el plano. La escala que confirmas se guarda en la planta. La medición añade, para cada red ya
  calculada, la medición UNE por piezas (codos, tes y reducciones), con los modificados que hayas hecho.
- Rejillas del as-built montadas como en el plano: en la cara de abajo del conducto (o en el lateral), sobre la
  chapa (por fuera, con la trasera apoyada en ella), con su largo a lo largo del conducto, sin cuello ni ramal. El conducto sigue hasta su tapa pasada la última
  rejilla: una punta sin caudal con medida fijada se dibuja y se mide con esa medida. Las rejillas abajo colgadas de
  un cuello también ponen su largo a lo largo del conducto.
- Te sin paso recto (el tronco llega de frente y se abre a izquierda y derecha, como en los ramales del garaje):
  el cuerpo de la te llegaba solo hasta el eje de los ramales y dejaba un hueco en la mitad de su boca; ahora pasa
  hasta la pared del otro lado y los ramales nacen enteros.
- Bifurcación rectangular dibujada como la UNE 100716 (3.9), que ya era como se medía: cada ramal a 90° sale del
  tronco con un codo de 90° de radio, con la pared interior en la del tronco, en vez de una caja. Va en el 3D, en
  el IFC (una sola pieza «Derivación») y en los puertos.
- Piezas como las figuras de la UNE 100716 (subida por Juancar): la bifurcación se mide como se dibuja, 3.9 con
  paso recto y un ramal, 3.10 «bifurcación doble» (el tronco se abre a los dos lados: los dos codos, sin tramo de
  tronco) y 3.11 «bifurcación triple» (paso recto y dos ramales), sin contar el tronco dos veces. El codo que no
  cabe con radio es en chapa el «codo recto» de 3.4 (fig. 3, en escuadra), dibujado y medido con S = 2(A+B)·(C+D+UT);
  el talón achaflanado queda solo para CLIMAVER.
- Resto de piezas repasadas contra la UNE 100716 y la UNE 100717, una a una: donde la norma define una sola pieza,
  RedAire ya no pone dos sueltas.
  - **Codo reducción** (100716 3.5): el codo de radio que cambia de medida es una pieza curva que pasa de una boca a
    la otra (antes, codo y reducción aparte); se mide con el desarrollo exterior y la boca de mayor perímetro.
  - **Pantalón** (100716 3.12): se dibuja con cada mitad de la boca común pasando a su pierna, con la separación
    abierta como en la figura (antes, una caja), y se mide como una pieza, S = 2(A+B)·(L+UT) con la boca común.
  - **Cuello** de rejilla (100716 3.17) en vez de «injerto».
  - **Te cónica y cruz cónica** (100717 4.6 y 4.9): el cono del paso recto va en la pieza, no como reducción aparte.
  - **Derivación en Y** (100717 4.10 y 4.11, cónica si las piernas son menores): L = L1 + L2 + L3, sin sumar el Ø.
  - **Injerto rectangular sobre circular** (100717 4.16): ØE = 2(A+B)/π, 1 ml.
- Fibra de vidrio (CLIMAVER) según su manual de montaje 2026 (Método del Tramo Recto) y la UNE 92315:2022: el
  codo por defecto es el MTR de tres piezas (dos cambios de 45°; el «redondo» por tapas sigue a elegir); el ramal a
  90° sale del tronco a 45° y gira otros 45° (derivación 2.4.1, pantalón 2.4.2 y triple 2.4.3); el codo que cambia
  de medida sigue siendo codo y reducción aparte (el codo reducción es solo de chapa). Aislamiento de un pantalón de
  chapa con el recargo del 40 % de la UNE 92315 4.6.
- **Zapato** de CLIMAVER (manual de montaje 2.4.4, ramificación lateral): el ramal más bajo que el principal sale a
  90° con su cara de aguas arriba unida al principal a 45° (10 cm, la separación de los cortes del manual); el de su
  misma altura sigue con la derivación MTR. Se dibuja, se mide por la cara exterior (UNE 92315) y el IFC dice qué
  pieza lleva cada ramal de la derivación (`Ramal1_pieza`: codo o zapato).
- **Eje guía** del trazado (propiedad EjeGuia de la red, pestaña Conducto): centrado (como hasta ahora), cara de
  arriba (enrasado al techo) o cara de abajo. Con una cara como guía, todos los tramos horizontales la mantienen a la
  cota del trazado, las reducciones salen excéntricas con esa cara recta (en circular, con el largo de la UNE-EN 1506
  para la excéntrica) y los montantes, rejillas y registros se ajustan. En el IFC la reducción (TRANSITION) lleva
  `Forma_reduccion` (concéntrica o excéntrica) y `Cara_recta`.
- IFC: las propiedades numéricas negativas (lo que una derivación de CLIMAVER descuenta por la UNE 92315) salían como
  0 por el exportador de FreeCAD; ahora salen con su valor.
- m² de CLIMAVER por la UNE 92315 con cada pieza como se dibuja: el codo MTR mide L1 + L2 + L3 por la cara exterior
  de sus tres tramos (3.2.2), el redondo su arco exterior (3.2.1) y la reducción su largo real de 7 a 1 del manual
  (antes, siempre codo en escuadra y reducción de 0,30 m).
- IFC: cada tramo y cada pieza llevan su material como IfcMaterial (acero galvanizado, panel de lana de vidrio…) y
  su medición UNE como propiedades (norma, piezas, m² de la UNE 100716 o ml de la UNE 100717; en CLIMAVER, lo que la
  pieza añade por la UNE 92315); la suma de todo el IFC da la medición de la red. Las tapas de los extremos cerrados
  van como IfcDuctFitting OBSTRUCTION y el pantalón como JUNCTION (antes, TRANSITION).
- Núcleo `redaire/core/asbuilt.py`: propone las capas de cada sistema, deduce la escala del dibujo de instalación
  comparando anchos dibujados con las etiquetas «A x B mm» (el técnico la confirma), saca el eje de cada tramo de sus
  dos caras, codos, reducciones y tes, lee medida, caudal y nº de tramo de las etiquetas, y las rejillas con su
  nombre y caudal («RR-03 (1193 m3/h)»). Lo que no entiende (tramo sin alto, extremo suelto) lo dice en avisos.

## 0.170.0 — 2026-12-12

- **Conversor de DWG propio, en Rust** (`tools/redaire-dwg2dxf`, con la librería acadrust, MPL-2.0): RedAire ya
  no necesita el ODA File Converter. La primera vez que cargas un DWG, el cuadro ofrece **Descargar el conversor
  de RedAire** (unos 6 MB, una sola vez, de las versiones de GitHub; se guarda fuera de la carpeta del banco y
  las actualizaciones no lo borran). Va antes que el ODA y LibreDWG, que siguen valiendo. Probado con los DWG de
  un garaje real de tres sótanos (export de Revit, 2018) y con DWG de R14, 2000, 2004, 2007, 2010, 2013 y 2018:
  lo que lee RedAire es idéntico a lo que da LibreDWG, en menos de un segundo por plano.
- La CI compila el conversor para Windows, Linux y macOS, lo prueba y lo publica en la pre-release
  «conversor-dwg-1.0.0».
- **Actualizaciones del conversor**: cada lunes GitHub mira si hay una versión nueva de acadrust; si la hay, la
  prueba y abre una PR (o un aviso si falla). Cuando RedAire trae un conversor nuevo, al cargar el siguiente DWG
  lo descarga solo y borra el viejo; sin red, sigue con el que tenías y te lo dice.

## 0.169.1 — 2026-12-12

Probado con los DWG de un garaje real de tres sótanos (export de Revit) y FreeCAD real: cada plano entra a su cota,
«Pinchar dentro» saca la zona de garaje y «Contar plazas» da lo que dice el plano en cada sótano.
- **DWG sin reconvertir**: el DXF convertido (ODA File Converter o LibreDWG) se guarda en una caché por archivo y
  fecha. Cambiar de planta, contar plazas o pinchar dentro ya no vuelve a convertir el plano, y no se acumulan
  copias en la carpeta temporal (antes, unos 260 MB tras una sesión con tres sótanos); se guardan los 8 últimos.
- **Zona de garaje**: si otra herramienta cierra su panel a medias, deja de escuchar la vista (antes daba errores
  de Qt en cada clic o tecla).

## 0.169.0 — 2026-12-08

**Garaje más rápido** (menos clics y cuadros; medido con el recorrido de clics reales en FreeCAD).
- **Toda la documentación** (barra Documentos y paso de Pasos del garaje): un solo cuadro con la carpeta; saca el
  informe, el BC3, un DXF por planta y el IFC, y dice qué ha salido y qué no.
- **Encadenar pasos** (casilla del panel Pasos, marcada): al terminar un paso y cerrar su herramienta, se abre la
  del siguiente.
- **Igual para los siguientes extractores** (cuadro del extractor o impulsor, marcado): los siguientes de la misma
  función, en plantas con el mismo control de humo, copian catálogo, clase de humos, montaje y ubicación sin volver
  a preguntar (lo dicen en la barra de estado; *RepetirAjuste* para que pregunte).
- **Salida del aire**: botón «Igual para los extractores que faltan».
- Arreglado: la marca rosa de «Conducto EI» contaba como eje al calcular y creaba una red vacía «RedConductos»
  (y lo mismo podía pasar con las marcas provisionales de otras herramientas).
- La CI recorre el garaje completo con clics de verdad en FreeCAD real y publica la tabla de tiempos por paso.

## 0.168.0 — 2026-12-08

Lo que pide la **guía de comprobación de ventilación del Ayuntamiento de Madrid** (uso residencial, enero de 2026)
y RedAire aún no comprobaba. Cada cosa pregunta lo que necesita, dice en vivo si cumple y tiene su paso en Pasos.
- **Garaje con ventilación natural** (HS 3 3.1.4.1): columna *Ventilación* en Datos del garaje. Sin extractores:
  la rejilla natural pregunta función (mixta; o admisión y extracción en garajes de ≤ 5 plazas y ≤ 100 m²), fachada
  (A, B opuesta, equidistante) y altura. Comprobar mira 8·qv por fachada, 25 m a la mixta más próxima, la
  equidistante si A y B distan más de 30 m (± 5 %), la separación de 1,5 m y si es aparcamiento abierto (DB-SI).
- **Aparcamiento robotizado**: 3 ren/h de extracción de humo (SI 5-2.2), 1 ren/h permanente, admisión abajo y
  cuadro de mandos de bomberos (ordenanza de robotizados de Madrid, 2011).
- **Salida del aire** (botón nuevo en la barra Garaje y paso de Pasos): cubierta (3 m a tomas; en Madrid 1 m sobre
  los edificios de 15 m y obstáculos, OCAS anexo I), zona pisable (2,5 m, 15 m al hueco, protección de 2,5 m) o
  calzada por rejilla (bajo rasante, ≤ 4 m/s), OCAS art. 20.
- **Basuras y trasteros**: aberturas mixtas (nueva *Posición*), 15 m a la más próxima, 1,5 m entre admisión y
  extracción y entre las aberturas de paso de cada trastero (HS 3 3.1.2 y 3.1.3).
- **Escalera protegida y vestíbulo de independencia** (tipos de local nuevos, DB-SI anejo A): ventanas de 1 m²,
  conductos de 50 cm²/m³ con rejillas a < 1 m y > 1,80 m, o presión diferencial (UNE-EN 12101-6, fuera de RedAire).
- **Boca de expulsión en cubierta**: con ventilación híbrida pide la altura mínima (1 m, 2 m transitable, obstáculos
  y 1,3 veces los cercanos, HS 3 3.2.1.5); con mecánica dice que el HS 3 no fija altura (RedAire deja 1 m).

## 0.167.0 — 2026-12-08

**⚠ Cambia lo que pone «Sectorización» en las redes de humos de garaje: ya no pone compuertas cortafuegos.** Una
compuerta cerraría la extracción de humos. El CTE DB-SI SI 3, apartado 8, punto 2 c) pide que los conductos de humos
que atraviesan elementos separadores de otros sectores sean **EI 60** (y E300 60 los que van por un único sector).
Ahora el tramo que cruza el sector queda marcado con **conducto EI** de 60 minutos, o los del elemento si son más
(SI 1 3.2 b), foseado de placa rosa por defecto. En las demás redes (zonas comunes, climatización) sigue la
compuerta KOOLAIR como antes. Ejemplo: garaje con un muro «SECTOR EI90» que cruza la red de extracción: antes, CF-01
KOOLAIR EI 90 con su ΔP; ahora, el tramo con «EI 90 placa rosa», sin compuerta ni su ΔP. Lo comprueban
tests/test_fire_duct.py y build_example (sala de ventiladores EI 90).

**Conducto EI (foseado)**, botón nuevo en «Trazado garaje» y «Editar red», con paso en Pasos del garaje. Pincha el
tramo y elige:
- **motivo**: paso de sector, vertical por fachada cerca de huecos u otro;
- **dónde va**:
  - **interior**: foseado de placa de yeso resistente al fuego («placa rosa»). Escribes las capas y la clasificación
    del sistema de tu fabricante; RedAire no tiene ficha de un sistema ensayado, así que quedan PENDIENTE.
  - **exterior**: conducto de doble pared **Jeremias SV-FT**, solo circular de Ø 130 a 800. EI 60 con 50 mm de
    aislamiento, clasificado i→o; o EI 120-240 con 100 mm. Datos de la ficha y la memoria técnica del fabricante.

**Vertical por fachada:** «📍 Medir hasta el hueco» y pincha la ventana. A menos de 1,50 m pide EI 30 (Ayuntamiento
de Madrid, consulta urbanística CU 58/13, por analogía con los conductos de cocina del DB-SI SI 1, tabla 2.1).

El panel dice qué EI pide la norma y si lo elegido la cubre:
- verde: la cubre;
- ámbar: falta un dato o hay que confirmarlo con el fabricante (sentido i↔o, Ø fuera de gama, conducto
  rectangular);
- rojo: no llega a los minutos que pide la norma.

Sale en el BC3 (ml), en el plano DXF (capa RA_PROTECCION_EI, marca EI-01…) y en el IFC (FireRating del tramo). La
compuerta con imán avisa en ámbar si la pones en una red de humos.

**Sala de ventiladores sector de incendio.** Si marcas la sala como sector (EI t), «Sectorización» toma sus muros
como muros de sector. En la red de humos el paso pide conducto EI; en otras, compuerta. La revisión de la sala dice
si el paso ya está protegido. Por el DB-SI, una sala de ventiladores de extracción no es local de riesgo especial (no
está en la tabla 2.1 del SI 1) y suele quedar dentro del sector del aparcamiento. Por eso, por defecto, «No es
sector».

**⚠ Sala-plenum: cambia el cálculo de las redes cuyo ventilador aspira de la sala** (solo si marcas la casilla
«Sala-plenum» de la sala de ventiladores; sin marcarla, nada cambia). El conducto descarga en la sala y el
ventilador aspira de ella. Entonces:
- la red se corta en el muro: los tramos de dentro de la sala no suman rozamiento ni piezas y salen del BC3, del 3D
  y del DXF, porque no son conducto;
- en el muro se suma la descarga a un recinto, ζ = 1 (se pierde la presión dinámica; ASHRAE Fundamentals, cap. 21).

Ejemplo (tests/test_plenum.py): conducto de 1000×700 con 20.000 m³/h que entra en la sala a 7,9 m/s. Antes se
sumaban el tramo de dentro de la sala y sus piezas como conducto. Ahora no se suman, y se suman 37,8 Pa de descarga
(½·1,2·7,94²).

La revisión de la sala comprueba, solo como aviso en ámbar (nunca rojo, no son norma):
- **velocidad del conducto de entrada** ≤ 100 % de la velocidad en la boca;
- **aire en la sala** ≤ 25 %, con v = Q / la sección libre mínima de 7 cortes entre el hueco y la boca. Ambos son
  criterios RedAire, editables en la sala (PctEntrada, PctSala);
- **delante de la boca**, 1 diámetro libre (AMCA; Aerovent FE-3500). Con menos, dice la curva de efecto de sistema
  de la AMCA 201 (V-W, U, T, S), con la ΔP PENDIENTE;
- **chorro enfrentado** a la boca (Aerovent: el aire debe llegar a ≤ 45°).

Como datos da el ventilador inmerso F300 60, con aviso si su «Ubicacion» no es inmerso, y la sala E300 60, o EI 60
si es sector (DB-SI SI 3-8). Ningún documento fija los m³ de la sala: por eso se miran velocidades y holguras.

**🌀 CFD de la sala**: el mismo OpenFOAM del barrido del garaje calcula el aire dentro de la sala. Al terminar abre
una imagen con la planta a la altura de la entrada, la planta a la de la boca y un corte por la boca. Da la
velocidad mediana, el p90 y la velocidad a 1 D delante de la boca.

La sala-plenum sale en el DXF («Sala-plenum de humos E300 60») y en el IFC (SalaPlenum, FireRating).

## 0.166.0 — 2026-12-08

**Repaso «Acompaña siempre al técnico»** en todos los ambientes (sin cambios de cálculo):

- **Planta de trabajo preguntada.** Ventilador, extractor, impulsor, rejilla natural, detección de CO, cuadros de
  mando y bomberos, zona de garaje, locales, locales de vivienda, vigas y pilares, reconocer plano, CFD,
  recuperador y todo lo que pide «pincha en el conducto» cogían la **primera planta** en silencio si la planta
  activa no era de este archivo. Ahora, con varias plantas, te pregunta en cuál trabajas y la deja activa.
- **Ventilador / UTA pregunta qué es** (fuera del garaje y de zonas comunes, que ya tenían su cuadro): equipo
  (UTA, ventilador, extractor o el nombre que escribas, propuesto según el ambiente), fabricante y serie
  (multifabricante, o «ninguno» con curva a mano), montaje y pérdidas internas de la ficha. Antes quedaba como
  «UTA» sin catálogo.
- **Terminales en conducto** (R, R): ya no dice «selecciona primero el conducto»; pide el clic en el conducto y
  abre el panel con ese tramo.
- **Flexible a difusores** (R, J): con varias redes pregunta en cuál (o en todas); antes iba a todas.
- **Pasos**: nuevos pasos opcionales para lo que estaba en la barra sin paso: impulsor (garaje), recuperador y
  fancoil (climatización), recuperador, vigas y pilares y compuertas cortafuegos (ventilación de viviendas),
  vigas y pilares (zonas comunes) y láminas con cajetín (todos).
- **«? Ayuda»** también en los avisos del CFD, del DXF, del ambiente elegido al empezar y de la Sala de
  ventiladores, que además pregunta la planta como las demás.

## 0.165.0 — 2026-12-08

**Sala de ventiladores** (botón nuevo en «Trazado garaje» y «Editar red», y paso en Pasos del garaje). Para salas
pequeñas con las piezas especiales muy juntas. Pinchas las esquinas de la sala (o dentro, con el plano; o una
polilínea cerrada) y RedAire te pregunta su altura libre y si es sector de incendio. Luego saca cada pieza a su
medida real: ventilador con sus accesorios, codos, reducciones, tes, compuertas y silenciadores. Las lista en el
orden del aire:
- rojo si se mete en un muro, el techo o el suelo, o choca con otra pieza, un pilar o una viga (choque físico, no
  norma);
- ámbar si RedAire la tuvo que achicar (radio reducido, codo de tacón, tramo más corto que sus piezas);
- el recto libre entre piezas, como dato.

Pincha una fila para verla en 3D, «Pieza especial aquí» para cambiarla y «Repasar» para volver a mirar.

**Pasos por los muros y el techo de la sala**: dónde cruza cada conducto, con su hueco (conducto con aislamiento +
50 mm por lado, criterio RedAire, VERIFICAR). Si la sala es sector EI t, el DB-SI (SI 1, 3.2) pide compuerta
cortafuegos EI t (i↔o) o conducto EI t; RedAire lo dice y lo marca en rojo si falta, salvo pasos de 50 cm² o
menos. Los huecos se ven en azul, van al BC3 (una partida por hueco) y al detalle.

**Detalle DXF de la sala**: planta con el contorno de la sala, cortes A-A (por el ventilador) y B-B con suelo, techo
y muros, y una marca por pieza y por paso con su leyenda. La sala va también al DXF del plano y al IFC (IfcSpace).
En cualquier detalle DXF, la leyenda baja bajo los cortes si estos bajan más (antes podía pisarlos).

## 0.164.0 — 2026-12-08

**Rejillas a lo largo del conducto: cara automática** (por defecto). Cada rejilla mira al lado con más zona de su
Voronoi; si el conducto va por el centro (los dos lados con 35 % o más de su zona), dos enfrentadas en la misma te
con la mitad de caudal cada una. Nunca mirando a un muro (borde de la zona de garaje), un pilar o el canto de una
viga a menos de 1 m; si los dos lados están tapados, abajo. Son criterios RedAire (no de norma) y el panel dice por
qué ha elegido cada cara; en la vista, una flecha por rejilla. Con la cara elegida a mano avisa de las que quedan
tapadas, y el imán lo avisa en vivo al colocarlas. También avisa si el conducto sigue más allá de la última rejilla
(fondo de saco). El Libro Blanco (AEDICI) no fija la cara: pide evitar el estancamiento y comprobarlo con CFD.

**Rejillas laterales que caben en el conducto, con su marco** (cambia la medida de algunas rejillas). Al alto se
le cuenta el marco: KOOLAIR da la medida exterior L + 28 × H + 28 (fichas 20-SH/21-SH, 22-5 y 25-H; en 20-DH,
22-5-I y 25-H-MI es HIPÓTESIS, a verificar en su ficha). La rejilla con marco debe cumplir H ≤ alto del conducto
− 50 mm (criterio RedAire) y, a lo largo, no salirse de la cara recta: hasta el extremo, el codo o la te (menos
medio ancho del conducto que llega) o la mitad de la distancia a la rejilla en línea de al lado. Ejemplo: rejilla
en línea a 300 mm de la tapa del final → cara de 600 mm → una 22-5 con marco de largo ≤ 600. Sin medida fija, el
cálculo elige una que cabe; con medida fija (a mano o de «Repartir caudal»), avisa. La propuesta «Rejillas a lo
largo del conducto» ya no fija la medida: antes podía poner una más alta que el conducto si aún no estaba calculado.

**Repartir caudal: medida más baja y alargada** (cambia la medida de algunas rejillas). De la fila de la ficha
que cumple caudal, ruido y Ak ≥ 4·q (mismo caudal y Ak en toda la fila), coge la más baja: p. ej. KOOLAIR 22-5
1200x300 en vez de 600x600. Si las redes ya están calculadas, la medida única del grupo cabe con marco en el
conducto más bajo donde va cualquiera de sus rejillas (alto exterior ≤ alto − 50 mm); si en esa fila no cabe
ninguna, sube de fila. El garaje de referencia sigue con 1000x200.

**Zonas de extracción (Voronoi): solo la norma.** Rojo solo si una zona pasa de 100 m² (HS 3 3.1.4.2-3 a). El
punto más lejano de cada zona sigue saliendo, como dato: ninguna norma lo limita (lo exigido es la separación
< 10 m entre rejillas, 3.1.4.2-3 b, que mira «Comprobar CTE»).

**CFD: fuente de cómo se modelan las rejillas de extracción** (sin cambio de cálculo). Salida con su caudal por su
Ak, sin alcance: la aspiración solo mueve el aire a una longitud de la rejilla (Krueger págs. a1-6 y a1-14, Titus
pág. B22, Price pág. EG-4). Sale en la ficha «?» del botón CFD.

## 0.163.0 — 2026-12-07

**Rejillas a lo largo del conducto** (garaje, barra Trazado garaje y paso «Pon las rejillas de extracción»): pinchas
el conducto y RedAire propone cuántas rejillas y dónde, el mayor de 1 cada 100 m² de la zona que sirve el
conducto, menos de 10 m entre ellas (HS 3 3.1.4.2-3) y una medida de catálogo con 4·q cm² (tabla 4.1). Las
reparte a partes iguales de superficie y lo comprueba con el Voronoi (si alguna zona pasa de 100 m², añade una).
Ves la propuesta en la vista, cambias el número, el modelo o la cara si quieres, y Aceptar las pone y las conecta.
El imán sigue para ponerlas a mano. Después, Repartir caudal y el barrido con el CFD.

**Repartir caudal con varias redes en una planta**: cuadro con el reparto entre redes, **automático** (cada red, el
caudal de la superficie de la zona de garaje que sirve; sin zona dibujada, por su número de rejillas, como hasta
ahora) o **manual** (el caudal de cada red). **Cambia resultados** en plantas con varias redes de extracción y zona
de garaje dibujada: antes iba el mismo caudal a todas las rejillas de la planta. Ejemplo: dos redes a 5 y 18 m del
borde de una zona de 25 m: la primera sirve 11,5 m (46 %) y la segunda 13,5 m (54 %). Con una red o sin zona,
igual que antes (el garaje de referencia no cambia: 18 rejillas × 900 m³/h).

## 0.162.0 — 2026-12-07

**Reconocer el plano de arquitectura** (garaje y viviendas): RedAire lee del DXF, DWG o PDF también textos,
atributos y bloques, y propone; el técnico confirma.
- **Reconocer plano**: qué es cada capa (muros, pilares, puertas, ventanas, rótulos, contornos de superficie,
  plazas, coches, mobiliario, cotas) y por qué. Se corrige en una tabla, se guarda en la planta y se recuerda para
  el siguiente plano con las mismas capas.
- **Contar plazas** (garaje): bloques de plaza o coche, recintos con tamaño de plaza (aunque cada lado sea una
  línea suelta cortada por el número) y huecos entre rayas; marca cada plaza en la vista y propone el número de la
  planta. Probado con los planos de un garaje real de tres sótanos: sale el número de plazas del plano en cada uno.
- **Pinchar dentro** (tecla I) en Zona de garaje, Local de vivienda y Local de zonas comunes: el contorno cerrado
  sale de muros, pilares, puertas y ventanas (las puertas abiertas se cierran por su hoja) y se ve su área. En el
  garaje pregunta si se descuentan los núcleos y pilares que quedan dentro (propiedad Descuento de la zona).
- **Locales desde el plano** (viviendas): dos esquinas que abarquen la vivienda; lee los rótulos (DORMITORIO,
  SALÓN, COCINA, BAÑO…) y la superficie escrita, saca el contorno de cada local y propone la tabla con tipo y área;
  al aceptar crea los locales y cuenta los dormitorios.
- Pasos de garaje y de viviendas con los pasos nuevos (opcionales).

## 0.160.0 — 2026-12-07

**Ventilación de viviendas (VMC individual, CTE DB-HS 3)**: el ambiente ya se puede elegir al crear un proyecto.
- **Local de vivienda**: pregunta la vivienda (y sus dormitorios si es nueva), dibujas el local sobre el DXF y
  eliges su tipo (dormitorio, salón, cocina, baño, aseo, lavadero, pasillo, cocina-comedor).
- **Datos de las viviendas**: caudales de la tabla 2.1, equilibrio de la vivienda, aberturas de admisión, paso y
  extracción (tabla 4.1) y el modelo de cada boca (Siber BE o S&P ALIZE BAR) y aireador (Siber EA M, EA ISO,
  EA ISO C).
- **Repartir caudal** en las bocas de los húmedos y **Comprobar HS 3**: informe por vivienda con la sección de los
  conductos (4.2.2) y la cocina de 50 l/s con conducto propio.
- **Condiciones de obra** (guía de comprobación): aireadores a más de 1,80 m (3.1.1-1 e), ventanas y puertas
  practicables ≥ 1/20 y ventilación natural complementaria (4.4 y 3.1.1-2), antirrevoco si varias campanas
  comparten conducto (3.1.1-3) y boca en el compartimento del inodoro o de la zona de cocción (3.1.1-1 f). Lo no
  indicado sale PENDIENTE.
- **Colocar y conectar**: una boca pinchada justo sobre el eje del conducto, a su cota o por encima, ya no queda
  suelta: se conecta con una bajada corta y se avisa.
- Los contornos cerrados de menos de 1 m² no se toman como local al dibujar locales.
- Comprobado con el **DB-HS con comentarios** (feb. 2025): tabla 2.1, tabla 4.1, equilibrado de caudales (comentario
  a la tabla 4.1) y 4.2.2 (2,5·q junto a un local habitable, 1,5·q en cubierta, sin mínimo en patinillo DB-HR o
  cuarto de instalaciones).
- Bocas y aireadores como la **justificación CTE HS 3 de Siber** (simple flujo autorregulable): aireador ≥ tabla
  2.1 por local y, si suman menos que las bocas, se suben hasta igualar.
- **Multifabricante**: cada vivienda elige autorregulable (Siber, S&P) o **higrorregulable por DIT** de Aldes
  (DIT 556R/18) o Siber (DIT 597R/23), con su zona climática; bocas y entradas de la tabla del DIT y red al caudal
  máximo.
- Barra «RedAire · Viviendas», Pasos propios, vertical hasta cubierta desde un local húmedo, locales en el DXF y
  como IfcSpace en el IFC. Montante, equilibrar, interferencias y simular pasan al menú.

## 0.159.0 — 2026-12-07

**Datos del catálogo S&P «Accesorios de montaje»** que pasó el técnico (silenciadores y accesorios de ventilador).
**Cambian resultados** (ΔP de silenciadores y presión pedida al ventilador con persiana):
- **Silenciadores SIL-CZO**: ΔP según la longitud (L = Ø×1 y Ø×2 del catálogo; Ø×1,5, la media: HIPÓTESIS) y
  medidas nuevas 1120, 1400 y 1600 (con su atenuación y Ø exterior). Ejemplo: SIL-CZO 630 a 8.800 m³/h, 18 Pa con
  L = 630, 23,5 con L = 945 y 29 con L = 1.260. Antes la ΔP no dependía de la longitud (edición anterior del
  catálogo, una tabla por modelo).
- **SIL-CZ**: el catálogo nuevo no da su ΔP; toma la del SIL-CZO de la misma longitud (cota superior, el bulbo
  solo añade pérdida) y lo avisa. La tabla SIL-CZ de la edición anterior (sin longitud) coincide ±10 % con la del
  SIL-CZO Ø×1; para Ø×1,5 y Ø×2 no hay dato publicado (VERIFICAR con S&P).
- **Persiana de sobrepresión PER-CR**: su ΔP (curva del catálogo según la velocidad en la boca del ventilador) se
  suma ahora a la presión que se pide al ventilador, con su aviso. Ejemplo: CHGT-800 a 16.000 m³/h, 8,8 m/s,
  ≈ 64 Pa.
- Siguen sin ΔP en el catálogo: acoplamientos, viseras, antivibratorios y antirretorno (aviso como hasta ahora).

## 0.158.0 — 2026-12-07

Repaso del garaje con FreeCAD real y clics de verdad, ahora con **dos sótanos** con lo mismo en el mismo sitio en
planta (como en las obras): Madrid con control de humo y admisión natural en el -1; otro municipio con admisión
mecánica en el -2; silenciador, accesorios, compuerta con imán, CO/NO₂, cuadros, Voronoi, CTE, informe, BC3, DXF e
IFC (prueba tests/freecad_real/clics_real.py, recorrido «garaje_completo»). Arreglado:
- **Varios sótanos**: al dibujar el -2, el conducto se enganchaba a la boca del extractor del -1 (y las rejillas,
  el silenciador y las piezas, a sus conductos), porque en planta están en el mismo sitio. Ahora cada clic solo se
  engancha a lo de la planta en la que trabajas (un montante que llega a ella sí vale), también con los enganches
  de Draft (zona, cuadros, detectores, pilares, textos).
- **Varios sótanos**: los extractores del -2 se quedaban sin red cuando las del -1 ya tenían cada una su
  extractor (el cálculo los ignoraba). Ahora cada ventilador con sus conductos tiene su red.
- **Zona de garaje**: tomaba como zona lo que quedó seleccionado de un clic anterior (la caja de un cuadro de
  mando: 0,05 m² de garaje). Ahora solo una polilínea horizontal de 20 m² o más, que no sea de RedAire, y lo dice;
  si no, pide las esquinas.
- **Pasos** dejaba de refrescarse (error en cada segundo) en cuanto había un panel de alarma de CO.
- **IFC**: un garaje de dos plantas tardaba más de 10 minutos en exportarse (BIM calculaba el área de cada pieza
  proyectando sus caras curvas); ahora unos 2 minutos.
- Silenciador, pieza especial, pérdida adicional, fancoil y ventilador: con algo seleccionado de antes ya no
  avisan «pincha UN punto»; piden el clic.
- **Cuadro de mando**: pregunta el arranque de los motores (va al BC3); antes ponía «variador» sin decirlo.
- **Datos del garaje**: columna «Trabajadores» (CO a 50 ppm en vez de 100 fuera de Madrid); antes no se preguntaba.
- Pasos del garaje: sectorización y compuerta con imán van antes de calcular y del BC3 (su ΔP y su partida
  cuentan).

## 0.157.0 — 2026-12-07

**Barras de climatización y de ventilación de viviendas solo con lo que aplica**, como en zonas comunes (antes, unos
55 botones de todo tipo):
- Climatización de oficinas, residencias y viviendas: barras «Trazado climatización» (Pasos, ventilador / UTA,
  recuperador, fancoil, conducto, ramal, montante, colocar y conectar), «Calcular climatización» y «Documentos
  climatización»: unos 35 botones. Difusores, flexible, despiece, bloquear medida, consultar y el resto de «Editar
  red» siguen en el menú RedAire.
- Ventilación de viviendas: lo mismo sin fancoil, difusores de climatización, flexible ni pérdidas térmicas, que no
  aplican a la ventilación del CTE DB-HS 3 (tampoco salen en el menú ni en Pasos).
- Pasos: en climatización el paso del equipo dice ventilador / UTA, recuperador o fancoil; en ventilación de
  viviendas, extractor o recuperador.
- La red de aire general (sin ambiente) sigue con todas las barras.
- Arreglado (visto con FreeCAD real): con el primer proyecto de la sesión, FreeCAD volvía a enseñar todas las barras
  generales al abrir la vista, encima de las del ambiente (también en garaje y zonas comunes). Ahora RedAire deja
  escrita en las preferencias de FreeCAD la visibilidad de sus barras, que es la que FreeCAD restaura.

## 0.156.0 — 2026-12-07

**Plantillas en DWG, PDF e IFC**, además de DXF, en «Plantas» → *Cargar plano* y en el asistente de plantas. Cada
plano va a su planta, a su cota, y se coloca, escala y gira como los DXF.
- **DWG**: se pasa a DXF con el ODA File Converter (gratuito) o con `dwg2dxf` de LibreDWG; RedAire busca el que
  tengas (también el que tenga configurado FreeCAD). Si no hay ninguno, el cuadro lo explica, deja buscarlo o
  descargarlo, y recuerda que GstarCAD y AutoCAD guardan como DXF.
- **PDF vectorial**: pregunta la página y la escala del plano (1:N); lee las capas del PDF o agrupa por color
  (rellenos aparte). Avisa si es un PDF escaneado y recuerda comprobar la escala con dos puntos.
- **IFC**: pregunta la planta del IFC y la altura de corte (1,00 m); corta muros, pilares, puertas, ventanas y
  escaleras, y dibuja las vigas en proyección. Opcional: crea las vigas y pilares de RedAire (avisos de descuelgue)
  y un local por cada IfcSpace con su nombre y contorno. Volver a cargar los pone al día sin duplicar.
- «Pasos» y la «?» explican los cuatro formatos.

## 0.155.0 — 2026-12-07

Revisión a fondo con FreeCAD real y clics de ratón de verdad (sala de reuniones, basuras con compuerta, garaje de 40
plazas y oficina, de principio a fin; nueva prueba tests/freecad_real/clics_real.py). Arreglado:
- **Colocar y conectar**: la rejilla pinchada junto a la punta de un conducto (a menos de 30 cm, o más allá) ya no
  pone una te con un tramo sin caudal en fondo de saco (la red quedaba «no validada»): el conducto sigue desde su
  punta hasta la rejilla y lo dice el recuadro al acercar el ratón («se conectará en la PUNTA del conducto»).
- **Colocar extractor** (garaje) y **Ventilador / Recuperador** (zonas comunes) ya no usan lo que quedó
  seleccionado de un clic anterior: antes, con un ramal seleccionado, el segundo extractor se ponía en el extremo
  de ese ramal sin pedir el clic, y en zonas comunes sin preguntar el local. Ahora siempre piden el clic (que
  engancha al extremo de un conducto si pinchas en él).
- **Recuperador** (climatización): antes del clic pregunta la serie del catálogo y la orientación de las bocas
  (impulsión y retorno hacia +X, +Y, −X o −Y); recuerda lo último elegido.
- **IFC de garaje**: las rejillas de admisión natural (210-TA) van en su planta y en el sistema «Admisión natural ·
  planta», con su ΔP de ficha; los detectores, centrales y cuadros, en su planta (antes colgaban del edificio y el
  IDS de RedAire fallaba en «Rejillas y difusores» en todo garaje con admisión natural).
- **Aporte de aire** en el muro (V60, 210-TA, 25-H): con locales uno encima del otro (trasteros de dos sótanos) la
  rejilla iba al local de otra planta; ahora al de la planta activa.
- **Colocar y conectar** en zonas comunes: el recuadro dice en qué local está el ratón y su caudal exigido (el
  caudal de partida de la rejilla lo reparte después «Informe y comprobación CTE»).
- Pasos de zonas comunes: «Dibuja el conducto de cada ventilador» (también el del impulsor). La nota de ruido de
  la comprobación habla del recinto donde va el extractor, no del local.

## 0.154.0 — 2026-12-07

Sala de reuniones (o gimnasio) de zonas comunes **sin recuperador**, con impulsor y extractor:
- «Datos de los locales» tiene la columna «Recuperador»: sin marcar (lo que trae un local nuevo), la sala va con
  impulsor y extractor; marcado, con recuperador. Con más de 1008 m³/h sin recuperador, NO CUMPLE (RITE
  IT 1.2.4.5.2) en rojo en el cuadro y en la comprobación.
- «Ventilador» pregunta el local y si colocas el **extractor o el impulsor** (IM-<local>; lo que dibujes desde él es
  impulsión). El paso de Pasos «Recuperador o impulsor» coloca el impulsor que falta.
- La comprobación pide la misma impulsión que extracción y no pide rejillas de aporte en el muro de la sala.
- Sin personas, la ocupación del DB-SI sale **ESTIMADA** en rojo para que escribas las reales.
- **Dibujar conducto**: si el primer clic es en la boca de un equipo o en el final de un conducto de otro circuito,
  toma ese circuito y lo dice (antes seguía con el último usado y la impulsión salía como extracción).
- Pasos: los arranques de 600 mm del recuperador ya no dan por hecho el conducto, y los locales que solo llevan
  recuperador o impulsor no piden «Aporte de aire» en el muro.
- «Colocar y conectar» en zonas comunes: en impulsión, **rejilla KOOLAIR 20-DH** de partida (antes «manual»), y
  con la 22-5 de extracción el tipo es «rejilla» (antes salía «difusor» y el IFC la marcaba DIFFUSER).
- **Compuerta cortafuegos (imán)**, botón nuevo y paso opcional de Pasos: acercas la compuerta al conducto y se
  pega a su eje; si cerca pasa por un muro de sector, la pared de un local de riesgo especial o un forjado
  sectorizador, salta a ese paso con su EI. Verde, ámbar (elige la EI) o rojo (≤ 50 cm² o ya hay otra), con la
  frase de qué hacer, la KOOLAIR FDR-3G / FDS-3G que va, su ΔP y la velocidad al momento. Si la red aún no está
  calculada, lo dice y qué hacer. «Pérdida adicional / compuerta» con tipo cortafuegos abre esta herramienta (antes
  pedía 50 Pa de partida y no decía la EI).
- IFC: si los elementos ya estaban en la planta de su propiedad «Planta», no se cuelgan dos veces (el IFC no
  era válido).
- En garajes y zonas comunes las redes nuevas salen sin «aire tratado» (ventilación con aire exterior): no piden el
  aislamiento del RITE en la impulsión.

## 0.153.0 — 2026-12-06

- **Asistente Claude** (barra Perfil, R, 0): chat con Claude dentro de FreeCAD. Mira el proyecto abierto (ambiente,
  plantas, equipos, redes, pasos, resultados y avisos), dice qué paso toca y qué botón pulsar, explica resultados
  y avisos, y **pregunta antes de cambiar nada** (recalcular o abrir una herramienta: «¿Lo hago?»). Usa la clave
  de la API de Claude que pongas en el panel (solo en este equipo).
- **Conectar con Claude Desktop / Claude Code** (MCP): las mismas herramientas desde Claude Desktop o Claude Code,
  sobre el documento abierto en FreeCAD (solo en este equipo, con permiso en FreeCAD para los cambios).

## 0.152.0 — 2026-12-06

- Garaje: «Rejilla de admisión natural» dice al momento cuántas lleva la planta, cuántas pide el HS 3 (1 por cada
  100 m², 3.1.4.2-3a), cuántas faltan y la superficie útil mínima (4·q, tabla 4.1).
- Prueba con FreeCAD real e interfaz del ambiente de zonas comunes ampliada: cubierta con plano, extractor
  guiado, vertical como descarga, compuertas, informe, y guardar y reabrir.

## 0.151.0 — 2026-12-06

Revisión de zonas comunes con un proyecto de principio a fin (prueba nueva) y el barrido de todos los botones
también en zonas comunes:
- **Extractor del local** guiado: pregunta el local y propone la serie por su caudal; se llama EX-<local>.
- **Recuperador** guiado: pregunta el local y pide el clic (antes iba al origen sin avisar). Ya no se engancha a la
  red del extractor del basuras (rompía la extracción exclusiva, HS 3, 3.1.2). Sus redes sin rejillas salen
  «PENDIENTE: aún sin rejillas», no «ERROR: falta el origen»; el aviso nombra las bocas (impulsión, expulsión…).
- **Vertical como descarga**: con el extractor abajo, la vertical lleva la boca de expulsión; su pérdida y la de la
  salida libre se suman a la del extractor. Antes quedaba como «fondo de saco» sin caudal y la comprobación decía
  NO CUMPLE el conducto exclusivo del basuras.
- La cubierta no exige altura libre de paso bajo el conducto (avisaba 0,40 m frente a 2,20 m).
- Los locales se nombran solos por tipo y planta (Basuras Sótano 1…); antes todos eran «Local Sótano 1».
- «Datos de los locales» fallaba con un dato vacío. El IFC dice cuántos locales van como IfcSpace.
- Pasos y la ayuda, al día (extractor, recuperador, aporte con 210-TA / 25-H, compuertas KOOLAIR).

## 0.150.0 — 2026-12-06

- **Vertical hasta cubierta** pregunta el origen y el destino: el local (o la planta) de donde sale y a dónde llega,
  la cubierta con su plano o una planta de encima (llega a su conducto). La cubierta es una planta más: «Plantas» →
  «Añadir planta» → «Cubierta del edificio», con su cota real y su DXF. Sin plano, la cota es ESTIMADA y se avisa en
  rojo, en el texto final y en el informe (VERIFICAR). Segundo clic en el plano de cubierta para la boca: si no está
  encima del patinillo, el conducto sale 0,5 m sobre la cubierta y corre hasta ella. Círculo de 3 m alrededor de la
  boca en el plano (capa RA_EXPULSION) para ver ventanas, puertas y terrazas (HS 3, 3.2.1.4).
- Zonas comunes con menos botones: las barras llevan solo lo que sigue Pasos (33 en vez de 54); lo poco usado
  (montante, editar red, equilibrado, interferencias, taller, texto y cotas…) queda en el menú RedAire.

## 0.149.0 — 2026-12-06

- RITE consolidado (tras el RD 178/2021), comprobado en el texto:
  - recuperación de calor obligatoria desde 0,28 m³/s expulsados (IT 1.2.4.5.2.1), con la unidad conforme al
    diseño ecológico, Reglamento (UE) 1253/2014 (IT 1.2.4.5.2.2);
  - la tabla 2.4.5.1 ya solo es exigible en piscinas climatizadas (IT 1.2.4.5.2.3); en el resto sale como referencia;
  - sala de ACS de más de 70 kW (sala de máquinas, IT 1.3.4.1.2.1): ventilación de IT 1.3.4.1.2.7, forzada
    ≥ 1,8·PN + 10·A m³/h; natural directa 5 cm²/kW en dos aberturas; a 50 cm de huecos y rejillas de otros locales.

## 0.148.1 — 2026-12-06

- Sala técnica de ACS: se alimenta con agua (intercambiadores, acumuladores y bombas), no es sala frigorífica.
  Fuera la UNE-EN 378-3 y la extracción de emergencia por refrigerante (y su columna). Ventila por el calor de sus
  equipos con el mínimo de 2 ren/h.
- CI con FreeCAD real: la sectorización ya no queda PENDIENTE (toma la ΔP de la KOOLAIR).

## 0.148.0 — 2026-12-06

- **Vertical hasta cubierta** (zonas comunes, guiada): eliges la planta del local y si la cubierta es transitable;
  el recuadro dice qué forjados cruza con las cotas de las plantas. Clic en el patinillo: se engancha al conducto y
  sube a la boca de expulsión (1 m sobre la cubierta, 2 m transitable; HS 3, 3.2.1.5), avisa de tomas a menos de
  3 m (3.2.1.4) y de la sectorización en cada forjado (3.2.3.5 → DB-SI SI 1, 3). Paso propio en Pasos y tabla en
  el informe de los locales.

## 0.147.1 — 2026-12-06

- **KOOLAIR 25-H-MI** (con malla antiinsectos): la ficha no da el efecto de la malla; RedAire usa la 25-H con la ΔP
  × 1,17 y el área efectiva un 7,5 % menor (aumento medio de resistencia de una malla antiinsectos en persianas,
  Greenheck «Effects of Screens on Louver Performance»; VERIFICAR con KOOLAIR). Se elige en «Rejillas de
  ventilación del local» y como rejilla de extracción.

## 0.147.0 — 2026-12-06

- **Compuertas cortafuegos KOOLAIR**: FDR-3G (circular) y FDS-3G (rectangular) a la medida del conducto, con la ΔP
  de su ficha al caudal del tramo (curvas FDR-3G digitalizadas; FDS-3G ajustada a su tabla, ±2 Pa). Ya no se queda
  el cálculo INCOMPLETO por falta de ΔP; aviso si pasa de 12 m/s o si el Ø no es un DN del catálogo; el BC3 lleva
  el modelo. Si se escribe otra ΔP en «Perdida», manda esa.
- **Rejillas de ventilación del local**: eliges V60 (intumescente, pared interior EI), 210-TA (toma exterior) o
  **25-H** (exterior, opción -MI con malla antiinsectos; nueva en el catálogo) y su medida sale de los cm² exigidos.
  En un local de riesgo especial, el informe recuerda que 210-TA y 25-H solo van en fachada.
- Garaje y zonas comunes: la retícula **KOOLAIR 22-5** sale de partida al colocar rejillas de extracción
  (comprobada con la ficha que pasó Juancar: coincide).

## 0.146.0 — 2026-12-06

- Zonas comunes, locales nuevos:
  - **Sala de reuniones** (IDA 2, 12,5 l/s·persona) y **gimnasio** (IDA 3, 8 l/s·persona) por ocupación (RITE
    IT 1.1.4.2); sin ocupación, la del DB-SI SI 3. Con recuperador: impulsión y extracción comprobadas en el local,
    «Recuperador de calor» en la barra de trazado y su paso en Pasos.
  - **Grupo de presión de agua fría**: calor de los motores (o 10 % de su potencia) y mínimo 2 ren/h.
  - **Sala técnica de ACS**: sala de máquinas por encima de 70 kW (riesgo especial bajo).
- Recuperación de calor obligatoria desde **0,28 m³/s** (RITE IT 1.2.4.5.2 según el RD 178/2021; antes 0,5).
  La tabla 2.4.5.1 sigue con los valores de 2007 y lo dice (VERIFICAR).
- Columnas nuevas en «Datos de los locales»: Personas y kW bombas / ACS.

## 0.145.0 — 2026-12-06

- **CT: proyecto tipo de la compañía**. Nuevas columnas «Compañía» y «Pérdidas CT (kW)» en «Datos de los locales».
  i-DE MT 2.11.03, 6.1.4 (natural, Cr 0,4, t 15 °C; comprobado con su ejemplo: 630 kVA, 7,5 kW, H 2,2 m →
  0,91 m² por rejilla); e-distribución: preferente natural, forzada con estudio (FYZ30000); UFD: VERIFICAR.
  Los ficheros antiguos ganan las propiedades al abrirse.

## 0.144.0 — 2026-12-06

- Zonas comunes: fuera las salas de calderas (no son de este ambiente).
- **Grupo electrógeno** completo: entrada de aire = aire del radiador + aire de combustión de la ficha (con
  radiador remoto, el calor irradiado a ΔT 10 K), aviso de qué dato falta, nota de la salida del radiador
  conducida y de los gases por su chimenea, y riesgo especial bajo «en todo caso» (DB-SI tabla 2.1).

## 0.143.0 — 2026-12-06

- **Zonas comunes, más simple y guiado**:
  - V60: RedAire busca en el DXF la cara exterior del muro (línea paralela a menos de 40 cm) y centra la rejilla en
    el espesor; si no la encuentra, lo dice. Con extractor en el local pone solo la admisión abajo (4·q); sin él,
    abajo y arriba.
  - «Informe y comprobación CTE» reparte y calcula antes: «Repartir» sale de la barra y de Pasos.
  - Pasos: si todos los locales son de ventilación natural, se salta extractor, conducto y rejillas.
  - Tras «Datos de los locales», el siguiente paso de cada local en la barra de estado.

## 0.142.1 — 2026-12-06

- V60: el muro es el lado del contorno del local más cercano al clic; la rejilla se lleva a ese lado y se gira con
  él (antes quedaba donde se pinchaba y sin girar).

## 0.142.0 — 2026-12-06

- **Ventilación natural del local con rejillas intumescentes KOOLAIR V60** (barra Zonas comunes): clic en el muro
  y pone la V60 (EI 120) abajo y arriba con la medida que dan los cm² exigidos en cada hueco: 4·q (HS 3 tabla 4.1,
  3.1.2 y 3.1.3) o, en el CT, Sr = P/(0,24·K·√(h·ΔT³)). Área libre del 60 % de la nominal (catálogo KOOLAIR serie
  V), pasos de 50 mm hasta 600x600 y varias a 200 mm si no cabe en una. El informe comprueba el hueco inferior y el
  superior y que la V60 llegue al EI de la pared; partida propia en el BC3. La V60 también se puede elegir en
  cualquier rejilla de admisión natural.

## 0.141.0 — 2026-12-06

- **Ambiente «Ventilación de zonas comunes»** (edificios de viviendas): basuras, trasteros, centro de
  transformación, CGBT, contadores, RITI, bombas PCI, calderas y grupo electrógeno. Aprovecha las plantas y DXF
  del proyecto. Conducto circular por defecto (bocas de TD, CAB y CVAB). Panel **Pasos** de principio a fin.
- **Local** (R, 9): contorno por clics sobre el DXF (cara interior de los muros) o de una polilínea cerrada; mientras
  dibujas, los m² y el caudal orientativo, y aviso si el contorno se cruza o no cuadra. La superficie útil es la del
  contorno salvo que escribas otra.
- **Datos de los locales**: todos en un cuadro, con el caudal exigido, la admisión y el riesgo especial del DB-SI
  al momento. **Repartir caudal de los locales** y **Informe y comprobación CTE de los locales** (resumen para la
  memoria: superficie, criterio y apartado, caudal exigido y de proyecto, extractor, rejillas, aporte, riesgo
  especial y estado).
- Los locales de riesgo especial cuentan como sector en «Compuertas cortafuegos»; salen en el DXF (capa
  RA_LOCALES) y en el IFC (IfcSpace con su caudal exigido).

## 0.140.0 — 2026-12-06

- **Ventiladores S&P IRB e IRT** (in-line de bajo perfil para conducto rectangular, el del centro de
  transformación): las 11 IRB (230, 180, 140 y 100 V) y las 9 IRT (400 a 160 V) del catálogo, con potencia,
  medidas, boca rectangular y espectro LwA de cada punto marcado; y el **IRB-355 ECOWATT** de su ficha EasyVent
  (4, 6, 8 y 9,8 V; pasa por el punto de la ficha, 4.924 m³/h a 80 Pa).
- Las TD EVO, CAB y CVAB ECOWATT eligen ahora la **menor tensión que cumple** (antes tomaban siempre 10 V).
- **Zonas comunes, cálculo por local con el CTE como criterio principal** (base del nuevo ambiente): caudal de
  HS 3 (tabla 2.2, 3.1.2 y 3.1.3) en basuras y trasteros, y RITE más su reglamento en el resto (HS 3, 1.1);
  riesgo especial del DB-SI (tablas 2.1 y 2.2: EI 90/120/180, puertas, vestíbulo) con la compuerta EI t (i↔o)
  en cada conducto que cruce (SI 1, 3); y aviso del DB-HR para el ruido del extractor.

## 0.139.0 — 2026-12-06

- **Catálogo para la ventilación de zonas comunes** (fichas EasyVent y Casals que subió el proyectista):
  extractores en línea S&P **TD EVO-150 y TD EVO-200 ECOWATT** y cajas **CAB-150 ECOWATT** y **CVAB-315
  ECOWATT** (curvas a 4, 6, 8 y 10 V, potencia y espectro LwA por bandas; a 10 V pasan por el punto ErP de la
  ficha), y silenciadores **Casals SIL-C y SIL-CN** (Ø 250-1250, atenuación por bandas con L = 1; 1,5 y 2·Ø,
  pérdida de carga por metro según la velocidad frontal). Salen en Silenciador, en Ruido y en el BC3.

## 0.138.0 — 2026-12-06

- **Ambiente climatización** (oficinas, residencias y viviendas, RITE): ya se puede elegir (antes ponía «en
  preparación»). Deja el circuito en impulsión y enseña la barra Climatización con «Simular con el ventilador
  real» y «Pérdidas térmicas del conducto», que no salían si el proyecto no tenía ese ambiente.

## 0.137.0 — 2026-12-06

- **Pérdidas térmicas del conducto** (R, 8, barra Climatización): temperatura del aire en cada boca con el
  aislamiento de la red, calor perdido frente al 4 % del RITE (IT 1.2.4.2.1.1), comparación con el aislamiento
  mínimo (IT 1.2.4.2.2, más de 70 kW) y aviso de los tramos que condensan. Botones «Verano» e «Invierno».

## 0.136.0 — 2026-12-06

- **Simular con el ventilador real** (R, 7, barra Climatización): con las medidas fijadas, corta la curva del
  ventilador elegido con la red y reparte el aire como en la puesta en marcha. Da el punto de trabajo y el caudal
  real de cada rejilla, con la red sin equilibrar o equilibrada, y marca las que se salen del ±10 %.

## 0.135.0 — 2026-12-06

- **Ruido en un local: directividad de cada boca por bandas** (VDI 2081-1:2022, ecuación 46 y tabla 15; solo
  valores): depende del área de la boca, de la frecuencia y de dónde está (techo o pared, arista, rincón). Se toma
  en el eje de la boca, del lado de la seguridad. Antes era Q = 2 en todas las bandas.

## 0.134.0 — 2026-12-06

- **Ruido por el conducto: codos.** Cada codo de 60° o más del camino resta la pérdida de un codo sin revestir de la
  UFC 3-450-01 (2003), tabla 7-6, documento público del Gobierno de EE. UU. (1, 2 y 3 dB de 63 a 8000 Hz). Es la
  alternativa a la VDI 2081, a la que remite la UNE-EN 12354-5. Los tramos rectos siguen en 0 dB.

## 0.133.0 — 2026-12-06

- **Ruido en un local: reverberación con los materiales** (UNE-EN 12354-6:2004, que subió el proyectista; solo
  valores de sus tablas B.1, C.1 y 1): eliges suelo, paredes y techo (o el α de la ficha del falso techo
  acústico) y las personas, y la absorción del local va por bandas. Antes se suponía T = 0,6 s.

## 0.132.0 — 2026-12-06

- **Ruido del ventilador por el conducto** (UNE-EN 12354-5:2024, que subió el proyectista; solo se citan sus
  apartados): en «Ruido» → «Rejillas en un local», a cada boca llega la potencia del ventilador (descarga en
  impulsión, aspiración en retorno y extracción) menos sus silenciadores, el reparto en cada derivación según las
  secciones y la reflexión final de la boca (E.4, con su ángulo sólido). Se suma al ruido propio de la rejilla.
  Tramos rectos y codos: 0 dB hasta tener los valores de VDI 2081 o ASHRAE, a los que remite la norma.

## 0.131.0 — 2026-12-06

- **Ruido (R, 6, barra Cálculo; paso opcional de Pasos)** (el proyectista: «necesito cálculos acústicos»), guiado:
  - *Ventilador al exterior*: pincha el ventilador y la ventana del vecino. Nivel de la descarga, la aspiración o
    el radiado frente al RD 1367/2007, anexo III, tabla B1 (área acústica y periodo; de noche manda) y, si no
    cumple, el silenciador S&P SIL-CZ/CZO más corto que lo arregla.
  - *Rejillas en un local*: pincha las rejillas o difusores y dónde se escucha. Nivel por su ruido propio frente
    al anexo II (tabla B) o a la tabla B2. Sin LwA de catálogo queda PENDIENTE, nunca «cumple».
  - «Guardar en el plano»: punto RU-… en el DXF (capa RA_RUIDO) y en las láminas.
- **Potencia sonora de los ventiladores por bandas (63-8000 Hz)**: las 6 fichas EasyVent (CHGT y CHAT) en el
  catálogo; otros modelos de la serie, estimados por semejanza (ESTIMADO); los que no traen datos (Casals) piden
  el espectro de la ficha (propiedad *EspectroLwA*). Sale en el informe y en el IFC del ventilador.
- Pendiente: el ruido del ventilador que llega por el conducto a los locales (atenuación de la red por bandas),
  a la espera de la UNE-EN 12354-5.

## 0.130.0 — 2026-12-06

- **Clase de presión de cada red según su ventilador** (decisión del proyectista): la clase SMACNA de construcción
  es la menor que cubre la presión máxima de la curva del ventilador elegido (modelo y ajuste). Antes todas las
  redes iban a 500 Pa. Propiedad *ClasePresionAuto* (desmárcala para fijarla a mano); el informe dice de dónde sale.
- **Espesor de rectangulares grandes**: cuando la tabla 2-47M (sin refuerzo) no da valor, se toman el espesor y la
  clase de refuerzo de las tablas 1-3M a 1-9M del SMACNA (2.ª ed. 1995), con la separación entre uniones del
  sistema de unión. Ya no salen «espesor PENDIENTE». Solo valores y cita de tabla; ningún texto del libro.
- Presupuesto (BC3): los conductos con refuerzo van en partida aparte («con refuerzo SMACNA clase X»).

## 0.129.0 — 2026-12-06

Revisión a fondo de todo el programa (el proyectista: «somete a test todo el programa»): cada botón pulsado en
FreeCAD real, cancelando y aceptando, en un documento vacío, en un garaje y en una instalación con recuperador, y
un garaje completo de principio a fin hecho como lo haría un técnico nuevo siguiendo Pasos. Arreglado:

- **Dos extractores en la misma planta** (dos redes de extracción, obligatorias con 15 plazas o más): cada uno
  con su conducto dibujado ahora es su propia red. Antes caían en una sola y daban «terminal no conectado al
  ventilador». Lo que se dibuja después unido a una de ellas va a esa red.
- **Pasos del garaje**: «Reparte el caudal y calcula» ya no sale hecho solo por haber calculado; hace falta
  pulsar «Repartir caudal», que es lo que pone el caudal exigido en las rejillas.
- **Colocar rejillas, Colocar terminales y Dibujar conducto** volvían a fallar si FreeCAD había cerrado su panel
  (al cerrar el documento con la herramienta abierta): ahora se abren sin error.
- **Consultar**: con el panel abierto, cerrar el documento daba errores en cada clic posterior.
- **Láminas**: una lista larga de marcas (TERMINALES) pasa a varias líneas en vez de ensanchar la leyenda (y
  agrandar el papel); la leyenda ya no toca el marco.
- **Informe**: el terminal crítico sale con su marca (RE-15), no con el número interno (R5); «1 par» de
  soportes; soportes sin datos para comprobarlos salen PENDIENTE, no «NO CUMPLE:» en blanco.
- Pruebas nuevas: todos los botones en cuatro situaciones (tests/test_every_button.py), el garaje de principio a
  fin (tests/test_garaje_de_principio_a_fin.py) y el barrido con la interfaz real de FreeCAD
  (tests/freecad_real/gui_sweep.py).

## 0.128.0 — 2026-12-06

- **Casals BOX-RLF, serie completa** (el proyectista: «¿puedes completar la serie BOX-RLF?»): 16 modelos de 50 Hz.
  A los 6 con ficha se suman la 400 T4 0,75 kW, 450 T4 1,1 kW, 450 T6 0,55 kW, 500 T6 0,55 kW, 560 T6 0,75 kW,
  630 T6 1,5 kW y las de dos velocidades 500, 560, 630 y 710 T4/T8.
  - Derivadas de las curvas de las fichas por las leyes de semejanza y ajustadas al caudal máximo y al punto ErP
    que publica Casals en su selector (las de dos velocidades: alta = la de la ficha, baja por semejanza).
  - Cada una lo dice en su nota; cuando llegue su ficha del selector, se sustituye la curva.

## 0.127.0 — 2026-12-06

- **Biblioteca propia de rejillas y ventiladores** (R, 5, barra Edificio; el proyectista: «2. biblioteca propia de
  rejillas y ventiladores»), como las de EasyDuct y guiada paso a paso:
  - Rejillas de cualquier fabricante: por medida, área efectiva, caudal mínimo y máximo, ΔP, LwA y alcance; RedAire
    las calcula y elige como las de serie.
  - Ventiladores: familia, modelo, clase de humos, motor y una o varias curvas de presión estática (m³/h, m³/s o
    l/s; Pa o mmca) con su dibujo en vivo.
  - Pegar la tabla desde Excel o desde el PDF; comprobación de los datos antes de guardar (área que no cabe, caudales
    al revés, curvas que suben…).
  - Partir de uno de serie; un ventilador propio con el mismo nombre que uno de serie lo sustituye (p. ej. con la
    curva de tu ficha del selector).
  - Se guarda en la carpeta de usuario (no se pierde al actualizar), sale en los desplegables de los documentos
    abiertos y se exporta e importa para pasarlo a otro ordenador.
- **Casals BOX-RLF**, nueva serie (fichas que pasó el proyectista): cajas centrífugas a reacción 400ºC/2h
  (EN 12101-3), 500, 560, 630 y 710 de 4 polos y 710 y 800 de 6 polos, con su curva a 50 Hz, rpm, potencia y peso.
  Comprobado: el punto ErP de cada ficha cae en la curva (±0,6 %) y el caudal máximo coincide.
- En el cuadro del extractor: «¿No está tu ventilador? Añádelo en Biblioteca propia (R, 5)».

## 0.126.0 — 2026-12-06

- **Texto en el plano** (R, 3; el proyectista: «7. texto libre», de lo que faltaba frente a EasyDuct): guiado,
  escribe el texto, tamaño y giro, y pincha dónde va (cada clic, otro igual). En la vista, en el DXF de la planta
  (capa RA_TEXTOS) y en las láminas con cajetín.
- **Medir y acotar** (R, 4; «5. medir y acotar en plano»): dos clics dan la distancia (y el desnivel); el tercero
  coloca la cota (trazos a 45°, en m, mm o cm). «Solo medir» no deja cota. En la vista, en el DXF de la planta
  (capa RA_COTAS) y en las láminas con cajetín.

## 0.125.0 — 2026-12-06

- **Serie S&P CHAT-N completa** (catálogo «Cajas de ventilación autolimpiantes desenfumage serie CHAT-N» que pasó el
  proyectista): 15 modelos. 4 polos 400, 450, 500, 560, 630 y 710; 6 polos 560, 630, 710 y 800, con curvas a 30, 40
  y 50 Hz; 4/8 polos 450 a 710 con velocidad alta (curva de 50 Hz) y baja (por semejanza, el catálogo no la dibuja).
  rpm, potencia y peso de la tabla del catálogo. Comprobado: el caudal máximo de cada curva coincide con la tabla.
- **Contraste catálogo / selector EasyVent**: en la CHAT/4-630-N y la CHAT/6-800-N el catálogo da entre un 5 y un
  20 % más de presión que las fichas del selector en el tramo medio (en los puntos de trabajo de las fichas: 4-630 a 11.405 m³/h,
  426 Pa en el catálogo frente a 359 en la ficha; 6-800 a 13.119 m³/h, 474 frente a 424). RedAire se queda con las curvas del selector para esos dos (más
  conservadoras) y avisa en el resto de comprobar el modelo elegido con EasyVent.

## 0.124.0 — 2026-12-05

- **Asistente de plantas** (el proyectista: «la altura libre de cada sótano puede ser diferente; los planos se
  deben cargar con su cota» y «asiste al técnico»): en 3 pasos pregunta cuántos sótanos (y plantas) hay, la cota
  del suelo y la altura libre de cada uno (cotas propuestas con forjado de 300 mm, para corregir con la sección) y
  el plano DXF de cada uno, y lo crea todo en un solo Ctrl+Z. Se abre solo con *Plantas* o *Datos del garaje* si no
  hay plantas, y con su botón en el panel Plantas.
- **«No sé la altura libre»**: se estima con las cotas (suelo de la planta de encima − forjado), queda marcada como
  estimada y *Comprobar CTE* la muestra PENDIENTE hasta que se dé la real (mínimo 2,20 m, CTE DB-SUA 2; Madrid
  2,30 m, NN.UU. 7.5.14). Nueva comprobación «Altura libre de la planta» en el informe.
- **Cada plano a su cota**: al cambiar la cota de una planta, su DXF se mueve con ella. *Importar DXF* pregunta la
  planta y confirma su cota (ya no «selecciona antes»); *Añadir planta* pregunta dónde (debajo = sótano), nombre,
  cota y altura libre.
- **Altura libre por planta en todo**: columna en la tabla de plantas; el eje de los conductos se coloca dentro de
  la altura libre de cada planta (a media altura entre la de paso y el techo) y el IfcSpace de la zona usa la
  altura libre de su planta.

## 0.123.0 — 2026-12-05

- **Curvas S&P comprobadas con el selector EasyVent** (fichas que pasó el proyectista): CHGT/4-560-6 14°,
  CHGT/4-710-5 18° y 20°, CHGT/4-800-3 24°: las curvas de RedAire coinciden con las de la ficha dentro del ±2 % en
  todo el tramo útil y el punto de trabajo dentro del ±1 %. No hace falta corregir nada.
- **Serie S&P CHAT** (cajas centrífugas 400ºC/2h), nueva: CHAT/4-630-N y CHAT/6-800-N con sus curvas a 25, 30,
  40 y 50 Hz digitalizadas de las fichas (punto de trabajo ±0,6 %). Prueba que lo comprueba.

## 0.122.0 — 2026-12-05

- **Acompañar al técnico en todo** (el proyectista: «¿hay algún proceso en el que no acompañes al técnico?»).
  Repaso con las reglas de la 0.117.0; lo que quedaba:
  - Colocar difusores y Pérdida adicional / compuerta pedían seleccionar antes: ahora piden el clic en el
    conducto (difusores: caudal y luego clic a clic, Esc termina).
  - Accesorios del ventilador con varios ventiladores: lista para elegir en vez de «selecciona UN…».
  - Componentes sin nada seleccionado: «Guardar una red como componente: pincha un conducto».
  - Actualizar resultados, Dimensionar de nuevo y BC3 calculan solos si hace falta en vez de «Primero calcula».
  - Todos los avisos y resultados de RedAire llevan «? Ayuda» con la ficha de su botón (también Equilibrar,
    Sectorización e Interferencias); desde un cuadro, la ficha sale encima de él y se puede leer.
  - Pasos: equilibrar, sectorización, interferencias, plano DXF e IFC como pasos opcionales.
- **Curva del ventilador en el informe**: curvas del modelo S&P (cada ángulo, velocidad o rpm), la del ajuste
  elegido, la curva de la red y el punto de trabajo (core/fan_chart.py).

## 0.121.0 — 2026-12-05

- **DXF con todo** (el proyectista: «exportación a DXF»): además de conductos, rótulos, flechas y montantes, el
  plano por planta lleva zona de garaje, vigas y pilares, ventiladores, silenciadores, compuertas y piezas
  especiales, admisión natural, detectores CO/NO₂, central y paneles, cuadros de mando y de bomberos y, a elegir,
  zonas Voronoi de rejillas y detectores y el CFD. Cada cosa en su capa RA_*, marca corta junto al símbolo y
  tabla «Garaje, equipos y accesorios» en la leyenda (core/plan_extras.py). Botón guiado: plantas, capas, carpeta.
- **IFC con todo** («exportación a IFC»): zonas de garaje como IfcSpace, vigas y pilares dibujados en RedAire
  (IfcBeam/IfcColumn; los del modelo BIM no se duplican), propiedades Bloqueo, Pantalon y Montante en los
  tramos, ClaseHumos, Montaje, Ubicacion y Catalogo en el ventilador. Botón guiado: enseña lo que va, opciones,
  y calcula + modelo BIM + IFC de una vez.

## 0.120.0 — 2026-12-05

- **Bloquear medida (ancho / alto)** (R, 2, barra Editar red), como en EasyDuct (el proyectista: «editar un conducto
  puesto y bloquear el alto o el ancho y recalcular»). Guiado: pinchas uno o varios tramos calculados (se
  resaltan), candado de ancho, alto, los dos o diámetro, «Aplicar y recalcular»; la otra cota la calcula RedAire.
  «Liberar» vuelve al automático. Un Ctrl+Z por aplicación. MedidasFijas admite `500x?` y `?x300` (también
  escribiéndolo en la celda Sección de resultados); Consultar, resultados e informe dicen «alto bloqueado»,
  «ancho bloqueado» o «medida bloqueada».
- **Ayuda «?» al día**: «★ Novedades de esta versión» (sale del CHANGELOG), temas de la hoja que no son un botón
  (deshacer, numeración, catálogos…) también en el buscador, fichas con párrafos de la hoja y del manual, y
  párrafo nuevo para 17 botones que no lo tenían. Una prueba exige que todo botón tenga su párrafo.

## 0.119.0 — 2026-12-05

- **Deshacer / rehacer (Ctrl+Z / Ctrl+Y) en todo RedAire** (el proyectista: «¿redo undo lo tenemos?»). Cada
  botón es un paso con el nombre de su menú y su cálculo automático dentro (antes el cálculo iba aparte y algunas
  herramientas no dejaban paso: repartir caudal, zonas, rótulos, interferencias, marcas de avisos, datos del
  garaje, plantas, escenas, resultado CFD…). objects.begin/end/undo_step/undoable, anidables; los botones que solo
  abren una herramienta no dejan pasos vacíos. El FreeCAD de pruebas lleva la cuenta de los pasos.

## 0.118.0 — 2026-12-05

- **Copiar o mover red, guiado** (R, O; antes «Copiar o mover zona», con dX/dY a mano), como en EasyDuct
  (el proyectista: «copiar una red y pegarla en otro lado o en otra planta», «acompaña al técnico»). Recuadro
  amarillo en 3 pasos: 1) pincha un conducto y se coge su red entera (tramos, rejillas, compuertas y ventilador)
  o usa lo seleccionado; 2) copiar o mover, planta de destino, giro 0/90/180/270° y simetría, y punto base;
  3) destino con vista previa que sigue al ratón. Retroceso vuelve un paso, Esc cancela. Al terminar calcula y
  dice el siguiente paso. Nuevo core/copy_xform.py (simetría, giro y traslado; giro de terminales).

## 0.117.1 — 2026-12-05

- **Garaje sin climatización en ningún sitio** (el proyectista: «el fancoil en este perfil no está»): además de la
  barra, en un garaje se ocultan del menú RedAire y de la lista «?» el fancoil, los difusores, el flexible, el
  recuperador y «Colocar ventilador / UTA», y los botones de climatización quedan desactivados.

## 0.117.0 — 2026-12-05

Auditoría del modo guiado («el programa tiene que guiar al técnico»):
- **Siguiente paso a la vista**: tras cada cálculo (al terminar de trazar, colocar, conectar…) la barra de estado
  dice el siguiente paso del panel Pasos y el panel se refresca.
- **Sin «selecciona antes»**: Silenciador, Pieza especial y Fancoil, sin nada seleccionado, piden el clic en el
  conducto (se enganchan al tramo o al vértice; Esc cancela). «Conectar terminales sueltos» sin selección
  conecta todas las rejillas y difusores sueltos.
- **Pasos de la red general** completos: Plantas y plantilla DXF (opcional, primero), … Revisa los avisos (se marca
  al pulsarlo), Informe y BC3.
- **Avisos y resultados**: sin red, dicen qué hacer en vez de no hacer nada; Avisos dice en la barra cuántos hay
  y cómo verlos; Redimensionar confirma lo hecho.
- **Montante a otra planta** dentro de Dibujar conducto, a la vista (antes en «Más opciones»).
- Botón **Ayuda** («?») también en los paneles de Zona de garaje, Vigas y pilares, Organizador y Plantas.

## 0.116.0 — 2026-12-05

- **Montante entre plantas** (botón en Trazado y Trazado garaje, paso opcional de Pasos, ficha «?»), pedido por
  el proyectista como en EasyDuct y para extracción y admisión (vale para cualquier circuito): cuadro guiado con
  circuito, planta y cota de origen, planta y cota de destino (por defecto, la altura de instalación de cada
  planta) y sección opcional; luego un clic en planta. Se engancha al conducto de esa cota en cada planta (al
  final a < 600 mm, o sobre el tramo a < 400 mm con te; criterios RedAire) y entra en su red; si no hay
  conducto en destino, dice que se trace desde el extremo del montante. Codos, cálculo y BC3 salen solos
  (core/riser.py, gui/riser_tool.py).

## 0.115.0 — 2026-12-05

- **Botón «?» ¿Qué es esto?** (primero de la barra Perfil, menú RedAire, atajo R, 1), pedido por el proyectista:
  pulsas «?» y luego cualquier botón de RedAire (o un paso del panel Pasos) y sale su **ficha** sin salir del
  programa: qué hace, cómo se usa (paso de Pasos), dónde está (barra y atajo), **normativa** con su apartado (las
  mismas constantes SRC_* que usa el cálculo, para que no se desfase) y **criterios propios de RedAire**, y los
  párrafos de la hoja de ayuda. La ventana tiene buscador (sin tildes) y la lista de herramientas por barra.
  Esc sale del modo «?» (core/helpdoc.py, gui/whatsthis.py).
- «?» en los cuadros (Datos del garaje, extractor, accesorios, detección de CO, CFD, plantas, copiar zona), botón
  Ayuda en los paneles de tareas (dibujar conducto, colocar, serie, imán, red, avisos) y un «?» junto a cada paso
  del panel Pasos.

## 0.114.0 — 2026-12-05

- **CFD sin salir de RedAire** (lo pidió el proyectista): el botón «Barrido del aire (CFD)» abre un cuadro guiado
  de 4 pasos con recuadro amarillo.
  - **OpenFOAM**: RedAire lo busca (carpeta guardada, OpenFOAM de ESI para Windows en AppData o Archivos de
    programa, Linux en las carpetas habituales, o el de CfdOF) y, si falta, lo **descarga e instala** (Windows:
    OpenFOAM v2212 MinGW de ESI, con barra de avance; detecta solo el final del instalador). Lo ejecuta con su bash
    de msys64, sin ventana de consola. CfdOF ya no hace falta. Avisa si solo hay OpenFOAM de la Foundation
    (blueCFD): el caso de RedAire es para el de ESI (gui/foam.py).
  - **Avance**: fase (malla de fondo, snappyHexMesh, checkMesh, simpleFoam), iteración y residuos iniciales
    leyendo los log.*, botón Cancelar (mata el árbol de procesos). Se puede cerrar el cuadro y seguir trabajando.
  - **Resultado en la vista** (grupo «CFD <planta>», casillas por capa): velocidad a 1,7 m, **flechas** cada 2 m,
    **cortes** verticales longitudinal y transversal por el centro de la zona, y **líneas de corriente** (RK2 sobre
    cubos de 0,5 m, desde las rejillas de impulsión, los huecos de admisión y una malla cada 4 m), coloreadas
    con los mismos tres colores. Ya no se manda a ParaView.

## 0.113.1 — 2026-12-05

- **Citas revisadas con la normativa que subió el proyectista** (solo se citan apartados y valores):
  - 15 m³/h·m² «REBT»: viene del Acta del GTREBT de la Comunidad de Madrid de 12-02-2004, punto 5 c)
    (ventilación forzada «suficientemente asegurada», ≥ 2 tomas por planta; volumen peligroso hasta 0,60 m).
  - Madrid: NN.UU. del PGOUM art. 7.5.14 (compendio 2025), altura libre de garaje 2,30 m y puntualmente 2,10 m
    bajo conductos; art. 7.5.15 tras la MPG 00/343 (BOCM 27-11-2023): ventilación según CTE, sin 7 ren/h.
  - CFD: criterios de aceptación del Libro Blanco de la Ventilación en Aparcamientos (AEDICI 2026, tabla 7-1):
    > 0,10 m/s a la altura de respiración y < 3 m/s en viales (< 5 m/s en rampas y rutas de escape). El resumen
    da ahora la velocidad máxima y los m² que pasan de 3 m/s.
  - NO₂: ningún texto de Madrid lo pide (solo CO); se mantiene por la UNE 100166 y el criterio del proyectista.

## 0.113.0 — 2026-12-05

- **Barrido del aire del garaje con OpenFOAM** (botón «Barrido del aire (CFD)», barra Garaje, paso opcional en
  Pasos). RedAire monta el caso él solo (core/cfd_case.py): dominio = zona de garaje × altura libre; vigas y
  pilares como obstáculos (refinado por distancia para que no se pierdan); rejillas de extracción y de impulsión
  con su caudal por el **área efectiva** de la ficha y en su dirección (el **alcance** sale del cálculo); admisión
  natural a presión ambiente. Malla blockMesh + snappyHexMesh (celda 0,5 m), simpleFoam k-ε.
  - Se lanza con el OpenFOAM del sistema o con el de **CfdOF**; si no hay, deja el caso escrito y explica cómo.
  - Al terminar pinta a 1,7 m: rojo < 0,10 m/s (aire casi quieto), ámbar 0,10-0,25, verde > 0,25, con resumen.
  - Antes de calcular: alcance de ficha de cada rejilla de impulsión frente al recorrido libre delante.
  - Probado con OpenFOAM v1912 (ESI): 38.000 celdas en 600 m², unos 40 s. Criterios RedAire, VERIFICAR.

## 0.112.0 — 2026-12-05

- **Cobertura de los detectores con Voronoi** (idea de Juancar): la zona de cada detector es la parte de la zona de
  garaje más cercana a él. En la planta, en verde las cubiertas y en rojo (relleno) las que tienen algún punto a
  más de 10 m + 10 % = 11 m (UNE 100166 4.23). Se actualiza sola al repartir o al poner cada detector, y en el
  cuadro de Detección de CO / NO₂ («Ver la cobertura») con la lista de detectores con huecos.

## 0.111.1 — 2026-12-05

- Clase de humos por defecto del extractor de garaje: **300 ºC/2h (F300 60, CTE DB-SI 3-8)**; 400 ºC/2h (F400 90)
  solo si la planta comprueba la UNE 100166 sin rociadores. Se puede elegir en el cuadro y en Propiedades.
- Selección del ventilador: pedir 300 ºC admite modelos certificados a 400 ºC (antes solo los de ficha «300»).

## 0.111.0 — 2026-12-05

- **¿Ventilador inmerso en la zona de humos?** Al colocar un extractor o impulsor de garaje, el cuadro guiado lo
  pregunta (nueva propiedad *Ubicacion*: inmerso en la zona de riesgo / fuera, en sala sectorizada o cubierta) y
  propone la clase de humos: extractor siempre (SI 3-8, UNE 100166 6.8); impulsor fuera de la zona de riesgo,
  ninguna (UNE 100166 6.9). La comprobación UNE de los impulsores lo tiene en cuenta.
- Recordatorio: el modelo y el ajuste del ventilador los elige el cálculo con el caudal y la presión de la red
  (el más pequeño que cumple); se puede fijar a mano en *ModeloVentilador*.

## 0.110.0 — 2026-12-05

- **Detección de CO / NO₂ guiada** (botón «Detección de CO / NO₂», barra Garaje y panel Pasos).
  - Nuevo *Municipio* por planta (Datos del garaje): Madrid y Alcobendas → detectores de CO + NO₂ (OCAS art.
    18-19 para el CO; NO₂, cobertura de 10 m, central y paneles por la UNE 100166:2025 4.23-4.24); otro → CTE
    HS 3 (solo CO). *DeteccionNO2* para forzarlo.
  - Cuadro con lo que pide la planta y lo que llevas: repartir detectores en la zona de garaje (malla de 14,1 m),
    detectores a clic (con el aviso de cuántos faltan y si quedan huecos), central y paneles de alarma.
  - Comprobar CTE: detectores de NO₂, cobertura de 10 m (+10 %) sobre la zona de garaje, central y paneles.
  - BC3: detector de CO + NO₂, central, panel «Atmósfera peligrosa — No acceder» y cableado de bus por planta (ml).
  - IFC: IfcSensor GASSENSOR para CO + NO₂ e IfcAlarm SIREN para los paneles.

## 0.109.0 — 2026-12-05

- **Pantalón bajo vigas y por altura libre.** Si con el alto limitado ninguna medida de la serie (UNE-EN 1505 y
  relación de aspecto de la red) lleva el caudal, el tramo se abre en 2 conductos iguales en paralelo
  («2×(800x200)», Q/2 por pierna, 100 mm entre ellos) y se vuelve a unir.
  - Cálculo: fricción con Q/2 en cada pierna; piezas «Pantalón, bifurcación» y «Pantalón, unión» con K de la Y a
    45° de SMACNA (14-14A / 14-13A) por pierna (HIPÓTESIS RedAire, verificar con fabricante).
  - Chapa, cuelgues, aislamiento y medición UNE de los dos conductos; pieza de pantalón en la medición y el BC3.
  - 3D: dos conductos en el tramo; la bifurcación y la unión se dibujan como su envolvente.

## 0.108.0 — 2026-12-05

- **Altura libre de paso bajo conductos** (CTE DB-SUA 2, apdo. 1.1: 2,20 m en zonas de circulación, 2,10 m en uso
  restringido). Nueva propiedad *AlturaLibrePaso* en cada planta (2200 mm por defecto; en garajes, la de la
  ordenanza municipal, p. ej. Madrid).
  - Dibujar conducto: el recuadro amarillo avisa en vivo si el conducto deja menos altura libre.
  - Salto bajo viga: si rompe la altura libre, el conducto se aplana (menos alto, más ancho) para respetarla; si ni
    así cabe, no salta y lo dice.
  - Cálculo: el alto de cada tramo se limita para respetarla (sale más ancho, dentro de la relación de aspecto
    de la red); si el eje está demasiado bajo, aviso.
  - Comprobar CTE del garaje: nueva fila «Altura libre bajo conductos».

## 0.107.0 — 2026-12-05

- **Salto automático de vigas al dibujar**: con la casilla «Saltar vigas por debajo» de *Dibujar conducto*
  (marcada por defecto), si el tramo pinchado choca con una viga dibujada o tomada del BIM, RedAire mete los
  puntos del salto: baja 300 mm antes de la viga hasta su cara inferior − 50 mm − medio alto del conducto, la pasa
  y vuelve a subir 300 mm después (criterio RedAire). Alto del conducto: el fijado en el panel o 300 mm; al
  calcular, el tramo bajo la viga se dimensiona para caber (0.106.0). Vigas seguidas se saltan de una vez.

## 0.106.0 — 2026-12-05

- **Dimensionado bajo vigas**: al calcular, cada tramo que pasa bajo una viga dibujada (o tomada del BIM) se
  dimensiona con alto ≤ el hueco (cara inferior de la viga − 50 mm de holgura − eje, por dos): sale más plano,
  respetando la relación de aspecto máxima de la red. Si es circular y no cabe, pasa a rectangular. Si no cabe
  ninguna medida, si el eje choca con la viga o si el tramo atraviesa un pilar, aviso en el cálculo.

## 0.105.0 — 2026-12-05

- **Vigas y pilares desde el modelo BIM**: en *Vigas y pilares*, «Tomar del modelo BIM» convierte las vigas y
  pilares de un IFC de estructura abierto en FreeCAD (IfcType Beam / Column) en vigas y pilares de RedAire (huella
  orientada, cotas reales), que el trazado tiene en cuenta en vivo. Volver a pulsarlo los pone al día sin
  duplicar. El recuadro amarillo avisa si el modelo los tiene.
- **Garaje en el IFC**: *Modelo BIM* añade el grupo «BIM · Garaje y accesorios» con los detectores de CO
  (IfcSensor COSENSOR), la central (IfcController), los cuadros de mando y de bomberos
  (IfcElectricDistributionBoard SWITCHBOARD), las rejillas de admisión natural (IfcAirTerminal LOUVRE) y los
  silenciadores (IfcDuctSilencer ROUND), con su modelo y datos.

## 0.104.0 — 2026-12-05

- **Vigas y pilares** (barra Edificio y panel Pasos, antes del trazado): el técnico los dibuja sobre el DXF con el
  recuadro amarillo guiándole. Viga: inicio y final de su eje, ancho y descuelgue. Pilar: centro y sección
  (a × b o Ø). O «Tomar del DXF» con sus contornos cerrados. Retroceso deshace.
- **Dibujar conducto** los tiene en cuenta en vivo: avisa si el tramo atraviesa un pilar («desvía el conducto») o
  pasa bajo una viga, con el alto máximo que cabe por debajo (holgura de 50 mm, criterio RedAire), o si el eje
  choca con ella. También entran en *Interferencias y pasos de muro*.

## 0.103.1 — 2026-12-05

- Pruebas al día con el nuevo orden del panel Pasos del garaje (datos → zona → extractor…).

## 0.103.0 — 2026-12-05

- **Zona de garaje** (barra Garaje y 2º paso del panel Pasos): el técnico marca el contorno real del garaje en la
  planta activa, pinchando sus esquinas sobre el DXF con el recuadro amarillo guiándole (área en vivo; Retroceso
  deshace; Enter o clic en la primera esquina termina), o seleccionando una polilínea cerrada del DXF. Su área
  pasa a la *SuperficieUtil* de la planta (suma de sus zonas) y es la base de Repartir caudal y Comprobar CTE.
- Las **zonas de extracción (Voronoi)** se recortan al contorno de la zona de garaje (también si es en L o
  cóncava): el área de cada rejilla es ya la real.

## 0.102.0 — 2026-12-05

- Garaje: al colocar una rejilla de extracción (imán o colocar y conectar), el recuadro amarillo dice en vivo la
  distancia a la rejilla de extracción más cercana de la planta y si cumple la separación < 10 m
  (CTE DB-HS HS 3 3.1.4.2-3 b; igual en la UNE 100166:2025, 5.3).
- Botón **Zonas de extracción (Voronoi)** (barra Garaje y panel Pasos): dibuja en cada planta la zona más
  cercana a cada rejilla de extracción, recortada al rectángulo de la plantilla DXF; verde si todas tienen
  ≤ 100 m² (1 cada 100 m², 3.1.4.2-3 a) y ningún punto a 10 m o más; rojo si no. Criterio orientativo: lo
  exigido sigue siendo la separación, que ya comprueba *Comprobar CTE*.

## 0.101.1 — 2026-12-05

- **Rejillas con imán**: la lista de modelos sigue al conducto. Junto a uno de extracción, retorno o admisión
  solo salen los de extracción (KOOLAIR 20-45-H, 22-5, 22-5-I, BEAK, GPD, KVE, DF-LIT-E retorno…); junto a uno
  de impulsión, los de impulsión. Recuerda el último modelo de cada uno.

## 0.101.0 — 2026-12-05

- **Garaje guiado de principio a fin**. El panel *Pasos* del garaje tiene ahora todo el flujo: datos del garaje,
  extractor, conducto, ramales, rejillas, admisión, silenciador, accesorios, detectores y central de CO, cuadro
  de mando, cuadro de bomberos, repartir caudal, comprobar CTE, informe y BC3. Cada paso se marca solo al hacerse.
- Botón **Datos del garaje** (barra Garaje): una tabla con todas las plantas (plazas, superficie útil, altura
  libre, trasteros, control de humo). Sin plantas, lleva a *Plantas y plantillas DXF*. Se abre solo al elegir el
  ambiente garaje, junto con el panel *Pasos*.
- Al colocar un **extractor o impulsor** se pregunta en un cuadro su catálogo (CHGT por defecto con control de
  humo), la clase de humos (400 ºC/2 h con control de humo) y el montaje.

## 0.100.0 — 2026-12-05

- *Montaje* del ventilador: colgado del techo (por defecto), apoyado en el suelo o en pared/cubierta. En el BC3,
  kit de suspensión (4 varillas, anclajes metálicos y amortiguadores de muelle a tracción) o bancada con
  antivibratorios; en ventiladores de humos, anclajes aptos para su clasificación.
- **Cuadro de bomberos** (barra Garaje): mando manual de la extracción de humos junto al acceso, con prioridad
  sobre el cuadro de mando y la central de CO (SI 3-8); partida en el BC3.

## 0.99.0 — 2026-12-05

- **Pieza especial a mano** (botón en «Trazado garaje» y «Editar red»): en un codo o cambio de sección eliges la
  pieza (codo de radio con R/D o R/W, codo de gajos, codo a inglete, transición con su θ, o K del catálogo del
  fabricante) y su K sustituye a la automática de ese nudo (SMACNA 14-10A/B/D/F, 14-11/14-12). Aviso si en ese
  nudo no hay codo ni cambio de sección. Pensado para la sala de ventiladores (extractor en el suelo y montante).

## 0.98.1 — 2026-12-05

- El cuadro eléctrico de mando sale por defecto como **DEMARO** (marca que usa el proyectista); la referencia
  del catálogo se añade en *Modelo*.

## 0.98.0 — 2026-12-05

- Botón **Accesorios del ventilador**: diálogo con las casillas de los accesorios de montaje del catálogo S&P del
  extractor o impulsor (acoplamientos F400, antirretorno, antivibratorios, tapa…) y la boca libre (conducto,
  persiana de sobrepresión PER-CR, visera, rejilla). Antes solo estaban en Propiedades.
- **Cuadro eléctrico de mando** de extractores e impulsores de garaje (barra Garaje): se coloca en planta y va al
  BC3 (RA5, ud, sin precio) con arranque, maniobra por la central de CO (HS 3 3.1.4.2-7) y, con *ControlHumo*,
  prioridad de evacuación de humo (SI 3-8).

## 0.97.0 — 2026-12-05

- **Silenciadores circulares S&P SIL-CZ / SIL-CZO** con botón propio (barras «Trazado garaje» y «Editar red»):
  se pincha en la ruta junto al extractor o impulsor; Ø automático (el menor hasta 10 m/s de la ficha, nunca menor
  que el conducto) o fijo, y longitud 1, 1,5 o 2·D. La ΔP sale de la ficha al caudal del tramo y entra en el
  cálculo; partida en el BC3 (RA5, ud, sin precio) con la atenuación por bandas 125-8000 Hz.
  Catálogo en `redaire/catalogs/silenciadores/sp_sil.json` (edición a VERIFICAR).

## 0.96.1 — 2026-12-05

- UNE 100166:2025 **opcional**: su cuadro solo sale con *ComprobarUNE100166* activado en la planta (por
  defecto, no: manda el CTE). *AislamientoAcustico* sigue desactivado por defecto.

## 0.96.0 — 2026-12-05

- **UNE 100166:2025 «Ventilación de aparcamientos»** (voluntaria; va en un cuadro aparte del informe y no
  cambia el CUMPLE / NO CUMPLE del CTE). Por planta:
  - caudal máximo = el mayor de 175 l/s·plaza (4.2.2) y 10 ren/h del volumen (4.1.2); nivel mínimo, la mitad;
  - aportación mecánica ≤ 80 % de la extracción; ≥ 2 extractores y, con uno parado, ≥ 50 % (5.3);
  - todas las aberturas de extracción a ≤ 0,5 m del techo; admisión en la mitad inferior (5.3.1);
  - área efectiva: extracción ≥ 4·q, aportación ≥ 4·q, **admisión natural ≥ 8·q** cm² (6.3, 6.6, 6.7);
  - velocidad en conductos ≤ 4 m/s, o 10 (extracción) / 8 (aportación) con aislamiento acústico garantizado
    (*AislamientoAcustico*); proporción ≤ 4:1 (6.2, 6.5);
  - extractores F400 90, o F300 con rociadores (*Rociadores*) (6.8);
  - detectores de CO **y NO2**: 1 cada 200 m², a 1,5-2 m, ningún punto a más de 10 m (4.2.3);
  - bocas de expulsión en cubierta a ≥ 3 m de tomas, ventanas y zonas con personas (6.12), a revisar.
- Nuevo criterio de caudal **«UNE 100166»** en *CriterioCaudal* (no entra en «máximo»).
- Solo se citan apartados y valores; el texto de la norma no está en el repositorio (derechos de UNE).

## 0.95.0 — 2026-12-05

- **Detección de CO en el modelo** (barra Garaje → *Detector de CO*; con Mayús, la central): detectores a 1,70 m
  del suelo. *Comprobar CTE*: 1 detector por cada 200 m² o fracción y altura 1,5-2 m (Ordenanza de Calidad del
  Aire y Sostenibilidad de Madrid, BOCM 16-04-2021, art. 19.4); BC3: detectores y central en RA5, sin precio.
- Propiedad de planta **OrdenanzaMadrid**: CO < 50 ppm siempre (OCAS art. 18.2), también sin trabajadores.
- **Corregido el origen del criterio «OCAS» 7 ren/h**: la OCAS 2021 no lo exige a garajes (art. 21.2.a se lo
  pide a los talleres; art. 18.3 remite al CTE). Queda solo como criterio comparativo de planos.

## 0.94.1 — 2026-12-05

- *Repartir caudal* elige la medida de las rejillas de extracción que cumple **también** la tabla 4.1 del HS 3
  (Ak ≥ 4·qve, equivale a vk ≤ 2,5 m/s en funcionamiento HS 3), no solo el ruido. Ejemplo: 22-5 a
  2.160 m³/h, 40 plazas: 450x450 (Ak 1.716 cm² < 1.920) → 600x600.

## 0.94.0 — 2026-12-05

- **Garaje, tabla 4.1 del HS 3 también en la extracción** (apdo. 4.1, págs. 70-71: el área efectiva de las
  aberturas de cada local es la mayor de 4·qv y 4·qve cm²; el HS 3 incluye aparcamientos en su ámbito, 1.1):
  - cada rejilla de extracción ≥ 4·qve cm²; total ≥ 4·qv.
  - Área efectiva Ak de catálogo = media de q / vk de la ficha (vk = velocidad en el área efectiva);
    210-TA: su Af. Rejilla manual o sin vk: PENDIENTE.
  - Caudales: los del HS 3 (qv = 120 l/s·plaza de la tabla 2.2; qve por equilibrado = su parte de qv). Si las
    rejillas van repartidas a 150 l/s·plaza (control de humo, SI 3-8, que no fija áreas), se escala su caudal
    por qv / extracción. *AdmisionNatural* = «extracción» usa los caudales reales.
  - Ejemplo: 18 rejillas 20-45-H 1000x200 a 900 m³/h (30 plazas): qve = 200 l/s → 800 cm² ≤ 915 → CUMPLE.
- Cambia/añade resultado de cálculo: revisión de ingeniería pendiente (needs-engineering-review).

## 0.93.3 — 2026-12-05

- **Admisión natural de garaje con la regla del CTE DB-HS HS 3 tabla 4.1**: área efectiva ≥ 4·q cm² (q en
  l/s); equivale a los 2,5 m/s de antes, ahora con su fuente. Informe y lámina: «mínimo 4·q = … cm²».
- Propiedad de planta **AdmisionNatural**: *aportación* (por defecto, q = 120 l/s·plaza: qv del HS 3 y
  aportación máxima del SI 3-8 a; criterio de los planos de referencia) o *extracción* (q = todo lo extraído,
  150 l/s·plaza con control de humo, por equilibrado). *Repartir caudal* dimensiona las 210-TA con ese q.
- La 0.93.2 pasó a usar siempre lo extraído: se deja como opción, no por defecto (el garaje de referencia
  real, 1,53 m², volvía a NO CUMPLE).

## 0.93.1 — 2026-12-05

- **Rejilla de admisión natural = persiana KOOLAIR 210-TA** de catálogo (*ModeloRejilla*; «manual» para otra
  con su % de área libre). Superficie útil = área frontal Af = (L − 0,014)(H − 0,109) de la ficha.
- **Repartir caudal** también reparte la admisión (120 l/s·plaza, HS 3) entre las rejillas naturales de la
  planta y elige una sola medida 210-TA para todas: la menor con v frontal ≤ 2,5 m/s; cada rejilla muestra
  su velocidad frontal y ΔP como toma (curva B de la ficha, leída de gráfico).
- BC3: «Persiana KOOLAIR 210-TA LxH» en RA3, en ud y sin precio.

## 0.93.0 — 2026-12-05

- **Garaje sin UTA**: con el ambiente garaje, la barra de dibujo es **«Trazado garaje»**: *Colocar extractor*
  (su red es de extracción), *Colocar impulsor* (su red es de admisión), conductos, rejillas y
  **Rejilla de admisión natural**. Se ocultan «Trazado» (Ventilador/UTA) y «Climatización».
- **Rejillas de admisión natural** (sin conducto): ancho, alto, % de área libre de la ficha (100 en un hueco)
  y modelo. Superficie útil = ancho × alto × % libre; sin el % queda PENDIENTE, nunca un 0.
  *Comprobar CTE* cuenta las aberturas de admisión (1 por cada 100 m², HS 3 3.1.4.2-3a) y suma sus
  superficies frente al mínimo a 2,5 m/s (criterio RedAire). En el BC3 van en RA3, en ud y sin precio.
- Panel **Pasos** de garaje: extractor → conducto de extracción → ramales → rejillas → admisión (natural o
  impulsor) → repartir caudal → comprobar CTE.
- Falta probarlo en FreeCAD real (probado con el FreeCAD simulado).

## 0.92.1 — 2026-12-05

- Botón **«✔ Terminar y calcular la red»** en *Rejillas con imán* y en *Colocar y conectar*: cierra la
  herramienta y recalcula (lo mismo que Enter o Esc, pero a la vista). Recalcula aunque no se haya
  puesto nada.

## 0.92.0 — 2026-12-05

- **Modo guiado al colocar rejillas y difusores**, como al dibujar conductos: recuadro amarillo arriba
  del panel (y en la barra de estado) con lo que hay que hacer ahora.
  - *Rejillas con imán*: la frase sigue al color de la rejilla bajo el ratón (verde: clic para ponerla;
    ámbar: se puede, con el aviso; rojo: por qué no cabe y qué probar). Un clic en rojo ya no es un
    clic mudo: dice por qué no se ha puesto.
  - *Colocar y conectar*: al mover el ratón dice a qué distancia está el conducto al que se conectará
    y lo une con una línea naranja discontinua; avisa si no hay conductos del circuito elegido.
- Falta probarlo en FreeCAD real (probado con el FreeCAD simulado).

## 0.91.0 — 2026-12-05

- **Dibujar conductos, más fácil.** La barra **Trazado** queda solo con los botones de dibujo, en el orden
  de trabajo: *Pasos* · *Ventilador/UTA* · *Dibujar conducto* (antes «Trazar conducto», R, T) · *Sacar
  ramal (te)* (nuevo) · *Colocar y conectar* · *Rejillas con imán*. Crear red, Rejillas en conducto,
  Conectar, Pérdida adicional y Copiar zona pasan a la barra nueva **«Editar red»**.
- **Modo guiado al dibujar**: arriba del panel, un recuadro amarillo dice qué hacer ahora (1 · origen,
  2 · siguiente punto, 3 · seguir o terminar) y qué pasará al pinchar donde está el ratón (boca del
  equipo, final de un conducto, «aquí saldrá una te»…). Lo mismo en la barra de estado. Botón
  **Terminar y calcular**; ejes, montante, planta y sección fija, aparte en *Más opciones*.
  Al terminar, la barra de estado dice el siguiente paso.
- **Sacar ramal (te)**: como Dibujar conducto, pero el primer clic tiene que caer sobre un conducto;
  si cae en vacío avisa y no pone el punto.
- **Panel «Pasos»** (a la derecha): equipo → conducto → ramales → rejillas → calcular → revisar, con
  ✓ en lo hecho y el paso que toca resaltado; cada paso es un botón. Se actualiza solo.
- **Corregido**: el conducto no se enganchaba al ventilador sin modelo (colocado con un clic en la
  planta); ahora su punto atrae el primer clic como una boca.
- Falta probarlo en FreeCAD real (probado con el FreeCAD simulado).

## 0.90.2 — 2026-12-04

- Garaje: **sin difusores ni flexibles** en las barras. Pasan a la barra «Climatización» (con fancoil y
  recuperador), que se oculta en el ambiente garaje; en Trazado quedan conducto, ventilador y rejillas.

## 0.90.1 — 2026-12-04

- **Colocar ventilador (R, Q) en un proyecto en blanco**: sin nada seleccionado, clic en la planta y el
  ventilador queda ahí, a la cota de conductos de la planta activa; luego se traza el conducto desde él.

## 0.90.0 — 2026-12-04

- **«¿Qué vas a hacer?» al empezar**: al activar RedAire sin documento, o con uno vacío sin ambiente, pregunta
  el tipo de proyecto (ventilación de garajes; viviendas, oficinas y residencias en preparación) o una red de
  conductos libre, crea el documento y lo prepara (circuito, sección, datos de planta y barras).
  Casilla «Preguntar al empezar»; siempre en el botón **Nuevo proyecto** (barra Perfil).

## 0.89.3 — 2026-12-04

- **Ambiente garaje más claro**: barra nueva **«RedAire · Garaje»** con *Repartir caudal del garaje* y
  *Comprobar CTE del garaje* (antes escondidos en el diálogo de Ambiente). Solo se ve en proyectos de garaje.
- Fancoil y recuperador pasan a su barra **«RedAire · Climatización»**, que se oculta en un garaje.
- **Corregido**: las plantas creadas después de aplicar el ambiente garaje no traían el grupo «Garaje»
  (plazas, superficie útil, altura libre…); ahora cada planta nueva lo trae.
- El aviso al aplicar el ambiente dice qué ha cambiado y el siguiente paso; la barra de estado indica el ambiente.
  Al cambiar de documento, las barras se ajustan a su ambiente.
- Falta probarlo en FreeCAD real (probado con el FreeCAD simulado).

## 0.89.2 — 2026-12-04

- **Buscar actualizaciones sin token**: consulta y descarga primero sin token; con el repositorio público
  (como presupuestos-bc3) es un clic, sin preguntas. Solo si GitHub lo niega usa el token guardado.
- El token se pide **como mucho una vez por sesión** y un token sin permiso ya no se borra (antes se borraba y
  se volvía a pedir cada vez). Se cambia con Ayuda → *Cambiar token*.
- Sin datos personales ni de obras reales en código, pruebas y documentación (repositorio público).

## 0.89.1 — 2026-12-04

- **Actualizar**: el aviso dice la causa (token caducado o mal copiado, token sin acceso a redaire-freecad,
  falta token o límite de GitHub); un token que no sirve se borra y se pide otro (hasta tres veces), con
  el enlace y los permisos para crearlo.
- Ayuda: botones **Cambiar token** e **Instalar desde zip** (GitHub → Code → Download ZIP), que no necesita token.

## 0.89.0 — 2026-12-04

- **Garaje, criterios de caudal como en planos reales de garajes**:
  por planta se calculan CTE DB-HS (120 l/s·plaza), CTE DB-SI (150 l/s·plaza), OCAS/PGOUM Madrid
  (7 ren/h × Su × H) y REBT (15 m³/h·m²); propiedad *CriterioCaudal* (auto, máximo o uno de ellos) marca el
  **criterio elegido**. Con control de humo nunca baja del SI 3. OCAS y REBT: artículo y página VERIFICAR.
- **Admisión natural**: *HuecosAdmisionM2* (superficie útil total) frente al mínimo = Qadm (120 l/s·plaza) /
  2,5 m/s, el criterio de esos planos (criterio RedAire; norma VERIFICAR).
- *Repartir caudal* pone **una sola medida de rejilla** por modelo (la menor del catálogo que cumple su LwA),
  como en los planos; respeta la que hayas puesto tú.
- **Rejilla en un nudo de paso** (el conducto sigue, como en garajes): va sobre el lateral del conducto mayor,
  junto al nudo, sin embocadura ni transición (antes salía de frente con dos transiciones en reloj de arena);
  su medida, con H ≤ alto del conducto − 50 mm (criterio RedAire).
- **Cuadro «Caudales garaje»** en la lámina de cada planta y en el informe HTML.
- Ejemplo de CI «garaje de referencia» (sótano -1): da los caudales del plano (12.960 / 16.200 /
  23.291 / 15.310 m³/h; 18 rejillas de 900 m³/h; 1,53 m² ≥ 1,44 m²).

## 0.88.1 — 2026-12-04

- **Proyecto de ejemplo de garaje** (CI): sótano de 40 plazas y 1000 m² con plantilla DXF (muros, pilares,
  plazas, rampa), dos redes de extracción con CHGT y persiana, admisión mecánica, reparto de caudal,
  comprobación CTE, interferencias, lámina, BC3, IFC y FCStd.
- Ventilador renombrado (VE-01): su nombre pasa a listados, avisos y lámina (antes salía «UTA»).
- Con el ambiente garaje, el título de la lámina es «Ventilación de garaje».

## 0.88.0 — 2026-12-04

- **Ambientes de proyecto** (barra Edificio, *Ambiente del proyecto*): plantillas por tipo de instalación.
  Primero **Ventilación de garajes**; viviendas, oficinas y residencias, en preparación.
- **Garaje** (CTE DB-HS HS 3 tabla 2.2 y apdo. 3.1.4.2; DB-SI SI 3 apdo. 8):
  - Al aplicarlo: circuito de trazado «extracción», sección rectangular y, en cada planta, el grupo «Garaje»:
    plazas, superficie útil, m² de trasteros, altura libre, trabajadores y control de humo.
  - **Repartir caudal**: 120 l/s·plaza (150 l/s·plaza si la ventilación hace de control de humo) + 0,7 l/s·m²
    de trasteros, repartido por igual en las aberturas de extracción de la planta.
  - **Comprobar**: por planta, CUMPLE / NO CUMPLE / PENDIENTE con su fuente: caudal, aportación máxima
    120 l/s·plaza y depresión, 1 abertura por cada 100 m², separación < 10 m entre las más próximas, 2/3 a
    ≤ 0,5 m del techo, dos redes con 15 o más plazas, detección de CO (50/100 ppm), ventiladores F300 60 (de la
    ficha o del modelo de catálogo), compuertas E300 60 si la planta pasa de 4 m, conductos E300 60 / EI 60.
    Informe HTML. Lo que falta (plazas, superficie, altura) queda PENDIENTE.

## 0.87.0 — 2026-12-02

- **Sectorización: compuertas cortafuegos** (barra Cálculo). Busca dónde cruzan los conductos los muros de
  sector de la plantilla DXF (capas con SECTOR, CORTAFUEGOS, «EI 90», «RF-120»… o las de *CapasSectores*) y los
  forjados marcados (*ForjadoSectoriza* en la planta) y dibuja la **compuerta cortafuegos automática
  EI t (i↔o)** que falte (CF-…), con t de la capa o de la planta (*ResistenciaSector*); sin dato, PENDIENTE.
  - Excluye las penetraciones de sección ≤ 50 cm². CTE DB-SI (2025), SI 1, apartado 3, punto 2 (página:
    VERIFICAR); se propone la alternativa a) (compuerta); la b) (conducto EI) queda a criterio del proyectista.
  - No duplica: si ya hay una cortafuegos a menos de 300 mm del cruce, se deja.
- Cálculo: una **compuerta cortafuegos o cortahumos sin ΔP de catálogo** (0 Pa) queda **PENDIENTE** y el
  cálculo sale INCOMPLETO hasta poner la ΔP de su ficha (antes contaba como 0 Pa).

## 0.86.0 — 2026-12-02

Flujo **openBIM** (coordinación con el modelo de arquitectura):

- **GlobalId estables**: cada elemento conserva su GlobalId IFC de una entrega a otra, aunque se recalcule y se
  renumeren los tramos (identidad por sus nudos, su pieza o su objeto; UUID v5 del documento). También los
  sistemas, las plantas y los puertos. El coordinador ve qué cambia de verdad y las incidencias BCF siguen
  apuntando a su conducto. Cada elemento lleva su rótulo en *Tag* (R-01, T7…).
- **Plantas del IFC de arquitectura** (panel Plantas): crea o actualiza las plantas con los nombres, cotas (en
  mm aunque el IFC esté en m) y GlobalId del IFC del arquitecto, y toma proyecto, emplazamiento y edificio. El
  IFC de RedAire usa los mismos nombres y GlobalId: los dos modelos se federan sin plantas duplicadas.
- Plantas del IFC con su **cota** (Elevation y colocación).
- **BCF 2.1** (*Interferencias* → *Exportar BCF*): cada choque y cada paso de muro es una incidencia con punto de
  vista (cámara al punto) y los GlobalId de los elementos implicados. Lo abren BIMcollab, Solibri, Navisworks,
  Bonsai/BlenderBIM, usBIM…
- **IDS al exportar**: si está *ifctester* en el Python de FreeCAD, el IFC se comprueba con el IDS de RedAire y
  se guarda el informe HTML al lado; si no, se avisa.

## 0.85.0 — 2026-12-01

- **Arreglo**: con una plantilla DXF de solo líneas rectas, la planta (que contiene la plantilla) entraba como
  eje de conducto y salía una red fantasma «RedConductos» con las líneas de la arquitectura. Ya no.
- **Interferencias y pasos de muro** (barra Cálculo). Cruza los conductos calculados (con su aislamiento) con:
  - los conductos de **otras redes** (no los contiguos de la misma red);
  - los **pilares** (polilíneas cerradas de capas PILAR / COLUMN… de la plantilla DXF), de suelo a techo;
  - las **vigas** (capas VIGA / BEAM…), con el **canto** que pongas en la planta (*CantoVigas*; sin canto
    no se comprueban y se avisa);
  - los **equipos** de otras redes y los **sólidos de otros oficios** del documento (p. ej. estructura de un
    IFC), por su caja.
  - Marca cada choque con un cubo rojo (grupo «Interferencias RedAire») y lo lista; clic para ir a él.
  - **Pasos de muro** (capas MURO / TABIQUE / WALL…): dónde cruza cada conducto y el hueco necesario (medida +
    50 mm por lado, criterio RedAire, VERIFICAR).
  - CSV para Excel con choques, pasos de muro y avisos. Las capas se reconocen por su nombre o se indican en la
    planta (*CapasPilares*, *CapasVigas*, *CapasMuros*).

## 0.84.0 — 2026-12-01

- **Equilibrado automático** (barra Cálculo, *Equilibrar redes*). Por cada terminal que no es el crítico,
  quita lo que sobra en su ramal:
  1. con la **apertura del terminal** si su catálogo trae curvas de regulación (núcleo de las KOOLAIR KVE:
     5, 10, 15, 20 mm), la más cerrada que no se pasa; su LwA sale de la misma curva (aviso si supera el límite);
  2. con una **compuerta de mariposa** en el tramo que llega al terminal, al ángulo que da el resto
     (SMACNA 1990, tabla 14-18 A circular / B rectangular); si ni a 60° llega, aviso.
  - Propuesta en pantalla y *Aplicar*: pone la apertura en el terminal (propiedad *Apertura*, que el cálculo
    ya usa) y dibuja las compuertas **CR-…** (pérdida adicional, compuerta de regulación, mariposa); quita las
    del equilibrado anterior y recalcula (dos pasadas).
  - Tolerancia: 5 % del ΔP crítico, mínimo 2 Pa (criterio RedAire, VERIFICAR).
  - Informe HTML: tabla de equilibrado por red.

## 0.83.0 — 2026-12-01

- **Corte horizontal** en el organizador (como los planos de sección de SketchUp): casilla *Corte* que deja
  solo la franja de la planta activa (o la elegida en el árbol), y barra para bajar el corte superior dentro
  de la planta. Solo cambia la vista: no toca el modelo, el cálculo ni el IFC.

## 0.82.0 — 2026-12-01

- Organizador: **ficha** del elemento al hacer clic (red, tramo o terminal: medida, caudal, velocidad y su
  máxima, pérdidas, LwA, embocadura…), como la *Info. de la entidad* de SketchUp.
- Organizador: **informe de lo seleccionado** (planta, sistema, red, grupo o elemento) en CSV para Excel
  (punto y coma, coma decimal): redes, tramos y terminales.
- **Componentes** (barra Edificio): guarda lo seleccionado con nombre («baño tipo con su extracción») en la
  biblioteca del usuario y lo inserta en este proyecto o en otro, en la planta elegida, con un clic para su
  punto base. Conserva circuito, medidas fijadas, modelos, caudales y etiquetas.
- Copiar zona: las copias conservan las medidas fijadas de las líneas y las etiquetas.

## 0.81.0 — 2026-12-01

- **Láminas de escenas**: una lámina con cajetín (PDF y DXF) por escena del organizador, con su planta, solo
  las redes visibles en la escena y su nombre en el título del plano.
  - *Planos con cajetín* (R, M): si hay escenas, pregunta: una por planta, una por escena o una escena.
  - Organizador → Escenas → botón *Lámina*.

## 0.80.0 — 2026-12-01

- **Organizador del proyecto** (R, Y), como el Esquema de SketchUp pero ordenado como el IFC. Panel fijo,
  en pestaña junto a Plantas:
  - **Plantas**: planta (IfcBuildingStorey) → red → clase IFC (ventiladores, terminales, compuertas, tramos,
    piezas…) → elementos. Con la plantilla DXF de cada planta.
  - **Sistemas**: circuito (IfcDistributionSystem, VENTILATION / EXHAUST) → red, aunque cruce plantas.
  - Casilla = ojo (mostrar / ocultar planta, sistema, red u objeto); clic selecciona (un tramo o una pieza:
    sus caras de la red) y centra la vista; doble clic cambia el nombre; buscador.
- **Estilos del 3D**: por tipo (como hasta ahora), por circuito, **por velocidad** (verde < 85 % de la máxima,
  ámbar hasta el 100 %, rojo por encima; criterio RedAire) y **por estado del cálculo**. **Rayos X**.
- **Escenas**: vistas guardadas en el documento (cámara, planta activa, visibilidad, estilo y rayos X):
  guardar, ir (doble clic), actualizar, borrar.
- **Etiquetas libres** (Fase 1, Zona A, Existente, Nuevo, Desmontar…): se ponen a lo seleccionado, tienen su
  ojo en el organizador y van al IFC (propiedad *Etiquetas* de cada elemento; las de la red, a todos sus
  elementos).

## 0.79.0 — 2026-12-01

- **Medidas fijadas al trazar**, como EasyDuct. En el panel de *Trazar conducto*:
  - *Sección*: auto (la de la red), rectangular, circular u oval.
  - *Ancho*, *Alto* y *Ø* con candado (🔒 fijar): con candado el cálculo usa esa cota; sin él, la calcula
    RedAire. Se puede fijar solo una (p. ej. el alto por el falso techo) y RedAire busca la otra.
  - Se guardan en cada línea (*Propiedades → RedAire · medida*) y se pueden cambiar después; 0 = libre.
  - *Fijar medidas* del panel de resultados sigue mandando sobre todo.

## 0.78.0 — 2026-12-01

- **Panel de plantas fijo**, como en EasyDuct: R, P lo abre como panel acoplado (pestaña junto a la vista
  combinada) y ya no desaparece al trazar, calcular o usar otras herramientas.
  - Sigue al documento activo y se actualiza al añadir o borrar plantas.
  - La planta activa sale marcada (▶ y negrita); **doble clic** en una fila la activa.
  - Botón *Aplicar cambios de la tabla* (nombre y alturas).
  - Vuelve a salir al activar RedAire si lo dejaste abierto; si lo cierras, no.

## 0.77.0 — 2026-12-01

- **Cuadrícula a escala de edificio**, como EasyDuct: 100 mm entre líneas y una línea gruesa cada metro
  (20 m de lado). Se pone al activar RedAire la primera vez, solo si la cuadrícula de Draft está con los
  valores de fábrica (1 mm); si ya la has cambiado, no se toca. Se ajusta en Preferencias → Draft.

## 0.76.0 — 2026-11-30

- Ventilador de catálogo: **qué lleva la boca libre** (aspiración en impulsión/admisión, descarga en
  extracción). Al elegir el ventilador pregunta: libre, conducto (acoplamiento elástico a otro conducto),
  persiana (solo descarga), visera o rejilla, según lo que trae el catálogo de ese modelo. Se cambia luego en
  *Accesorios → BocaLibre*, que manda sobre las casillas de esa boca.

## 0.75.1 — 2026-11-30

- Ventilador: **transición opcional** de la boca (o del último accesorio en línea) al primer tramo de
  conducto, p. ej. 305x265 → Ø250. Casilla *Transición* en Accesorios, sin marcar; solo aparece si la boca y
  el conducto no coinciden. Largo: 15° por cara, 150 mm mínimo (criterio RedAire, VERIFICAR). Se dibuja,
  retira la caja y sale en el BC3 (ud, sin precio). ΔP: no se suma (aviso).

## 0.75.0 — 2026-11-29

- **Accesorios de montaje de los ventiladores S&P**, opcionales (casillas en *Propiedades → Accesorios*):
  - CVHT: ACOP RECT F400 ASP/IMP, viseras CVD/CVA, antivibratorios PAVZ (n.º por peso), tapa CHTI
    (catálogo CVHT, PDF pp. 7-8).
  - CHGT: ACOP RECT CHGT/CGT F400, visera CVD, persiana PER-CR (pág. 330).
  - TD-SILENT: antirretorno MCA-S, enderezador MPC-S, acoplamiento a rectangular MAR-S, rejilla MRJ-S
    (págs. 30-31).
  - Se dibujan con sus cotas; los de línea retiran la caja lo que miden. BC3: partidas RA5 en ud, sin precio.
    IFC: propiedad *Accesorios* del ventilador.
  - Avisos: accesorio de boca libre en la boca con conducto; ΔP sin dato de catálogo (no se suma).
- CI: PNG e IFC de cada ventilador con sus accesorios.

## 0.74.0 — 2026-11-29

- BC3: los **fancoils** de catálogo (Daikin FWD) salen en el capítulo de equipos (RA5), en ud y **sin
  precio**, con velocidad, caudal de la red, presión disponible y frío/calor de las tablas del fabricante
  en el texto. Ventiladores (CVHT, CHGT, TD-SILENT…) y recuperadores ya salían; bocas y lineales van en
  terminales (RA3). Sin tarifa de equipos: se valoran en Presto.
- CI: BC3 del fancoil y de cada ventilador de catálogo en FreeCAD real.

## 0.73.0 — 2026-11-29

- **Hoja de ayuda** dentro de RedAire (botón en la barra Perfil, atajo **R, U**, y menú RedAire).
  - Resumen de bolsillo: flujo de trabajo, todos los atajos, imán (anclajes, cara opuesta, alineación,
    flexible), copiar o mover zona, numeración al calcular, catálogos y estado del cálculo.
  - Ventana que no bloquea: se puede tener abierta mientras se dibuja.
  - *Ayuda y versión* tiene ahora dos pestañas: Hoja de ayuda y Ayuda completa.
- Prueba: la hoja lista todos los atajos de los comandos (si se añade uno, falla hasta ponerlo).

## 0.72.1 — 2026-11-29

- Copiar zona: si la copia lleva su equipo (ventilador, fancoil o recuperador) o va a otra planta, es una
  **red nueva** con los datos de la original (antes se juntaba con la original en una sola red y daba
  error). Si no, las líneas copiadas prolongan la red automática de su circuito.

## 0.72.0 — 2026-11-29

- **Copiar o mover zona** (botón nuevo en Trazado, atajo R, O), como EasyDuct.
  - Copia o mueve lo seleccionado (Ctrl+clic o recuadro con Mayús+B): líneas de conducto, terminales,
    compuertas y pérdidas, ventiladores y recuperadores.
  - Desplazamiento en planta, X e Y; opcionalmente a otra planta, conservando la altura sobre el suelo.
  - Las copias guardan circuito, modelo, medida y caudal; los rótulos siguen la numeración libre (R-05,
    DL-04…). Las redes se rehacen al calcular.
  - Las líneas de la plantilla de arquitectura no se copian.
- CI: el ejemplo de lineales se copia a la planta 2 y calcula las dos redes.

## 0.71.0 — 2026-11-29

- **Líneas de alineación** en el imán de rejillas, bocas y difusores lineales (como EasyDuct).
  - Al acercarte a un conducto, los puntos a la misma X o a la misma Y (en planta) que otro terminal ya
    puesto son anclajes «alineada con R-xx».
  - Cerca de uno (150 mm), la rejilla se engancha y se dibuja una línea discontinua hasta el terminal con el
    que queda alineada.

## 0.70.1 — 2026-11-29

- Rejilla 21-SVC/21-DVC: el marco sobresale 20 mm del tubo (valor representativo; antes 12). Con 12 mm la cara
  vista quedaba a unos 8 mm de la pared y en los visores IFC la rejilla casi no se veía.

## 0.70.0 — 2026-11-29

- **Rejillas enfrentadas** (por ejemplo, extracción de garaje a las dos caras del conducto), con el imán:
  - Con una rejilla ya puesta, la cara contraria muestra el anclaje «enfrente de R-xx».
  - Al engancharse, la segunda rejilla sale de la misma te, que pasa a ser cruz; vale en conducto circular
    y rectangular.
  - La separación mínima entre rejillas sigue valiendo en la misma cara y entre puntos distintos.
- Cálculo de la cruz: cada ramal con la tabla de te de SMACNA, con aviso (criterio: SMACNA no tiene tabla de
  cruz).
- CI: el ejemplo «ejemplo_svc» lleva dos 21-SVC enfrentadas.

## 0.69.4 — 2026-11-29

- **Rejilla 21-SVC/21-DVC puesta en el lateral de un conducto circular** (con el imán): se dibuja sobre la pared
  del conducto, a lo largo de su eje. El cuello corto de la te queda dentro de la rejilla y no se dibuja; antes la
  rejilla salía sobre ese cuello, separada del conducto. El cálculo no cambia (la te de la rejilla).
- CI: ejemplo «ejemplo_svc» (3 rejillas en la pared y 1 al final del conducto).

## 0.69.3 — 2026-11-29

- Difusor lineal: el flexible llega a la boca del plenum. La boca se dibuja en el centro, bajo el flexible; antes
  quedaban dos bocas en los extremos y el flexible no tocaba ninguna. En el catálogo, con L > 1200 mm, el plenum
  lleva 2 bocas: queda anotado como VERIFICAR.

## 0.69.2 — 2026-11-29

- IFC: el difusor lineal sale como IfcAirTerminal DIFFUSER, como pide el IDS; antes salía NOTDEFINED.
- CI: ejemplo «ejemplo_lineales» (3 DF-LIT-E-4.0 y 1 boca KVE con flexible), con IFC, imagen y FCStd.

## 0.69.1 — 2026-11-29

- Dibujo de los difusores lineales: la boca del plenum se dibuja arriba, que es donde llega el flexible. En la
  PFL-RL va en un lateral; queda anotado en el dibujo.

## 0.69.0 — 2026-11-29

- **Difusor lineal Koolair DF-LIT-E-4.0** con plenum PFL-RL. Datos leídos de las tablas del catálogo, columna a
  columna:
  - Impulsión con descarga horizontal (pp. 9-10) y vertical (pp. 11-12); retorno con lama (pp. 13-14) y
    retorno sin lama con plenum, -R (pp. 15-16).
  - Pasos de aire de 15, 20, 33, 40 y 50 mm y largos de 600, 1000, 1500 y 2000 mm.
  - ΔP, LwA, Vk y alcance (X, o Y en vertical).
  - Selección automática por caudal y LwA, o medida fija «LIT-<paso>-<largo>».
  - Plenum PFL-RL (p. 4): ancho B, alto F, Ø de la boca C; 1 boca hasta 1200 mm y 2 por encima.
  - Con 2 bocas RedAire lo une con una sola: el reparto queda como VERIFICAR.
  - Conexión siempre con flexible del Ø de la boca del plenum. Dibujo en 3D del marco, el plenum y sus
    bocas, e imán (cara de abajo o punta). Se rotulan DL-01…
- Las **bocas** fijan también el Ø de su ramal al de su medida, como los difusores con plenum.

## 0.68.2 — 2026-11-29

- **Difusores lineales con plenum de boca**: nuevo tipo de terminal «difusor lineal». Se conectan siempre
  con flexible tipo Biflex, igual que las bocas. Los difusores rotacionales siguen con flexible solo si la
  red tiene «Flexible a difusores».

## 0.68.1 — 2026-11-29

- Las **bocas se conectan siempre con flexible (tipo Biflex)**, aunque la red no tenga «Flexible a
  difusores».
  - Tramo circular de flexible desde la te hasta la boca, como mucho 1,5 m (RITE IT 1.3.4.2.10.3).
  - Pérdida de carga ASHRAE con compresión; se dibuja con su espiral y va al IFC como segmento flexible.
- Imán: nuevo campo «Flexible a la boca» (por defecto 500 mm; de 100 a 1500 mm). Es la bajada desde la
  cara del conducto hasta la boca y se recuerda entre sesiones.

## 0.68.0 — 2026-11-29

- **Bocas de extracción e impulsión Koolair**, nuevo tipo de terminal «boca»:
  - **KVE** (extracción) y **KVE (impulsión)**, Ø100, 125 y 160:
    - Gráficos de selección técnica del catálogo KVE (p. 71), leídos del trazado vectorial.
    - Datos de diseño con el núcleo abierto 20 mm. Las curvas a 5, 10 y 15 mm quedan guardadas para
      equilibrar, con ΔP y LwA en cada isolínea de 20 a 40 dB(A).
  - **GPD** (extracción, 5 mm de núcleo), **GPDI** (impulsión, 6 mm) y **BEAK** (extracción, aluminio),
    Ø80 a 200: tablas de selección y dimensiones del catálogo de bocas (p. 57).
  - Selección por caudal y LwA, ΔP de la boca, dibujo en 3D (placa, núcleo y cuello), IFC y medición.
  - Imán: las bocas se pegan solo a la cara de abajo del conducto o a su punta libre, con los mismos
    puntos de anclaje que las rejillas. Se rotulan B-01, B-02…

## 0.67.0 — 2026-11-29

- **Puntos de anclaje de las rejillas con imán** (como EasyDuct). Al acercar la rejilla, la cara del
  conducto muestra sus anclajes:
  - el primero posible;
  - el primero con recto suficiente tras la pieza anterior (1,5 × lado mayor, en impulsión);
  - el centro del hueco libre;
  - el último posible.
  - A menos de 150 mm de uno, la rejilla se engancha a él: se ve más grande y el panel dice cuál. Entre
    medias sigue por pasos de 50 mm.

## 0.66.1 — 2026-11-29

- Imán del trazado en la aspiración y en la descarga de los ventiladores de catálogo (CVHT, CHGT, TD) y en
  la toma de aire de los fancoils. Las bocas libres atraen el conducto y el primer tramo sale en su eje.

## 0.66.0 — 2026-11-29

- **Ventiladores S&P TD-SILENT y TD-SILENT ECOWATT** (helicocentrífugos en línea), nuevos catálogos.
  - Curvas extraídas del trazado vectorial del PDF:
    - TD-SILENT: velocidades VL/VM/VR (pp. 25-28).
    - ECOWATT: tensión de control 4, 6, 8 y 10 V (pp. 38-42).
  - Selección automática del modelo y de la velocidad (o tensión) que cumple.
  - Potencia absorbida de la tabla de características (pp. 23 y 36), para la SFP.
  - Comprobación: el caudal en descarga libre de cada curva coincide con la tabla (±3 %), salvo el
    TD-500 ECOWATT a 4 V. Allí la curva llega a 274 m3/h y la tabla dice 240; se usa la curva y queda
    anotado.
- **Caja de los TD** a su medida (pp. 24 y 37).
  - Zona de mantenimiento: la planta del equipo, con acceso desde abajo, porque el cuerpo-motor se
    desmonta sin tocar los conductos (pp. 20-21 y 33).
  - Conexión eléctrica: caja de bornes orientable 360°, posición VERIFICAR.

## 0.65.0 — 2026-11-29

- **Caja de los ventiladores de catálogo** S&P CVHT y CHGT, a su medida, con la boca en el arranque de la red.
  - En impulsión la red sale de la boca de impulsión; en extracción entra por la aspiración.
  - Sale en 3D, en la planta «como en CAD» de las láminas y en el IFC.
  - Fuentes:
    - CVHT: catálogo pp. 5-6, horizontal; boca D x E a F1 de arriba.
    - CHGT: catálogo p. 329.
- **Zonas de mantenimiento de los ventiladores:**
  - CHGT: barrido de sus puertas de inspección a ambos lados, con fondo igual al ancho de la puerta F
    (p. 327: «puertas de inspección a ambos lados»).
  - CVHT: lado de la transmisión (motor y correa, «a la derecha visto desde la boca de impulsión»,
    p. 1). S&P no da distancia: criterio y PENDIENTE.
- **Conexión eléctrica del motor** en el lado de servicio (VERIFICAR: no está acotada).

## 0.64.2 — 2026-11-29

- Conexiones de los recuperadores con los planos del fabricante:
  - **S&P CAD-COMPACT** (catálogo pp. 55-57): armario eléctrico en el lateral de acceso a filtros y dos
    salidas de condensados 1/2" en ese lateral, abajo, a la cota K de cada extremo (256 a 594 mm según
    modelo).
  - **Luymar UR-EC** (catálogo 2020 p. 46): desagüe Ø12 mm abajo en la cara de bocas, entre las dos bocas.
  - **ARFIT ECOEVO 3 H** (catálogo CTA26B1 p. 135): cuadro QE arriba en el módulo central de un lateral
    largo; desagüe Ø22 abajo en el lateral opuesto.
- Siguen como VERIFICAR las cotas que los planos no dan:
  - posición del armario a lo largo (CAD-COMPACT y ARFIT);
  - cara de bocas del desagüe en Luymar.

## 0.64.1 — 2026-11-29

- Calor de los FWD-AF (batería adicional, 4 tubos): tabla Daikin 4TW60222-1_C (hoja 6/7).
  - Aire a 20 °C; agua a 50/45, 60/50, 70/60 y 90/70 °C.
  - AireCalorFancoil «tabla» (por defecto) usa la temperatura de aire de la tabla de cada modelo: 22 °C en
    los AT y 20 °C en los AF.

## 0.64.0 — 2026-11-29

- **Calor del fancoil al caudal de la red** (FWD-AT, 2 tubos). Tabla de capacidad de calefacción Daikin
  4TW60222-1_B (hoja 5/7).
  - Datos: aire a 22 °C; agua a 50/45, 60/50, 70/60 y 90/70 °C; tres caudales por modelo; sin extrapolar.
  - Propiedades nuevas AireCalorFancoil y AguaCalienteFancoil.
  - En el informe y en el IFC (Calor_kW, Agua_caliente_l_h, DP_agua_calor_kPa).
  - La batería adicional de los FWD-AF (4 tubos) necesita su propia tabla: sin ella no se da calor.

## 0.63.0 — 2026-11-29

- **Frío real del fancoil al caudal de la red.** Se cargan las tablas de capacidad de refrigeración Daikin
  FWD-AT/AF (4TW60222-1, hojas A, B y C).
  - Datos: aire a 22/16, 25/18 y 27/19 °C; agua a 6/11, 7/12, 8/13 y 9/14 °C; tres caudales por modelo.
  - Se interpola en el caudal sin extrapolar: fuera de tabla se da el extremo, con aviso.
  - Salen potencia total y sensible, caudal de agua y ΔP de la batería.
  - Propiedades nuevas AireFancoil y AguaFriaFancoil.
  - Va en el informe y en el IFC (Frio_total_kW, Frio_sensible_kW, Agua_fria_l_h, DP_agua_kPa).

## 0.62.3 — 2026-11-29

- FWD: la entrada de agua es la boca inferior y la salida la superior.
  - Daikin lo recomienda en sus fancoils FWV/FWL/FWM (manual 4PW17548).
  - El manual del FWD, su databook, el kit de válvulas y los planos de instalación no lo indican.
- El paso de cables sigue sin cota en toda la documentación del FWD: sigue VERIFICAR.

## 0.62.2 — 2026-11-29

- Daikin FWD: posición real de las bocas de agua y del desagüe, leída del plano dimensional 4TW60224-1A
  (hoja A: FWD04-10; hoja B: FWD12-18).
  - Vistas laterales: cotas desde el extremo de admisión y desde la cara superior.
  - Lateral izquierdo y derecho según LadoAgua.
  - Batería principal 4 y adicional 4DF; desagüe horizontal Ø17 a 28 mm de la base.
- Sigue como VERIFICAR:
  - qué boca de cada par es la entrada (el plano no lo dice; se toma la más baja);
  - la posición del paso de cables (no está acotado).

## 0.62.1 — 2026-11-29

- Daikin FWD: conexiones contrastadas con el manual de instalación 4PW17549-1. Las fuentes de las
  conexiones citan ahora la página:
  - batería con conexiones a la izquierda y girable 180° (p. 1);
  - desagüe del lado hidráulico por el panel lateral, tubo Ø3/8" (p. 2);
  - cables por el panel lateral opuesto y regleta tras el panel inferior (p. 3).
- Las cotas sobre la cara siguen como VERIFICAR: el texto del plano 4TW60224-1A trae los números sin decir a
  qué se refieren.

## 0.62.0 — 2026-11-29

- **Conexiones de equipos** (core/equip_ports.py): agua fría y caliente, condensados, refrigerante y
  eléctrica de fancoils y recuperadores.
  - Daikin FWD: batería principal y adicional (4DF, solo AF) en el lateral hidráulico, rosca 3/4" (04-10) o
    1" (12-18), plano 4TW60224-1A; desagüe Ø16 mm (databook ECDEN11-400 p. 2); cables por el panel
    lateral opuesto (FWD-AT p. 25).
  - Recuperadores: eléctrica en el lateral del cuadro (LadoCuadroElectrico) y desagüe de condensados.
  - Se conoce la cara; la cota sobre la cara va como VERIFICAR (no viene en el texto de los planos).
  - Propiedad PuertosEquipo en cada equipo; en la lámina, símbolo y código (AI/AR, CI/CR, C, RL/RG, E) en
    las capas RA_PUERTOS_AGUA/COND/FRIG/ELEC y tabla «Conexiones de equipos» en la leyenda.
  - IFC: IfcDistributionPort PIPE (CHILLEDWATER, HEATING, DRAINAGE, REFRIGERATION) y CABLE (ELECTRICAL).
- **Imán en las bocas de los equipos**: al trazar, el conducto se pega a la boca libre de un recuperador o
  de un fancoil (radio triple del normal) y el primer tramo sale en el eje de la boca.
- IFC: «Conexiones» vacía («-») ya no rompe el retoque.

## 0.61.2 — 2026-11-29

- Recuperadores: la zona de mantenimiento va por defecto en el lateral de las conexiones eléctricas (Luymar
  UR-EC, puertas de inspección en ese lateral). Propiedad nueva LadoCuadroElectrico (por defecto «lado
  expulsión-retorno», el catálogo no fija cuál de los dos laterales largos); LadoMantenimiento admite «lado del
  cuadro eléctrico» (por defecto), un lado concreto, ambos o ninguno.

## 0.61.1 — 2026-11-29

- Zonas de mantenimiento sin PENDIENTES en los equipos de catálogo: Luymar UR-EC por modelo (manual de
  instalación, ap. 10: 500 a 900 mm), S&P CAD-COMPACT 500 mm (manual p. 12, cota C, inspección y
  limpieza in situ). Compuertas cortafuegos: Koolair no da distancia (FDR-3G p. 22, FDS-3G p. 28); la zona
  es la compuerta con sus dos registros de UNE-EN 12097 4.3, a lo ancho del conducto (lo que debe
  alcanzarse desde la trampilla). Solo queda «criterio/PENDIENTE» para un equipo o modelo sin datos.

## 0.61.0 — 2026-11-29

- **Zonas de mantenimiento** en las láminas (capa RA_MANTENIMIENTO, rayadas, marcas ZM-01…, tabla en la
  leyenda con fondo, fuente e interferencias): fancoils Daikin FWD (500 mm lado agua, 720 con válvulas, y
  200 mm el opuesto; plano 4TW60229-3), recuperadores (ARFIT ECOEVO 3: 750 mm, catálogo p. 135; S&P
  CAD-COMPACT y Luymar UR-EC sin distancia del fabricante: 600 mm por criterio y PENDIENTE) y compuertas
  cortafuegos Koolair (mecanismo accesible e inspección anual, FDS-3G pp. 2, 9, 24 y 28; sin distancia: 600 mm
  por criterio y PENDIENTE). Aviso si un conducto pasa por dentro. Propiedades nuevas: LadoMantenimiento
  (recuperador), LadoAgua y ValvulasFancoil (fancoil), LadoMecanismo (compuerta cortafuegos).

## 0.60.0 — 2026-11-29

- **Flechas de sentido del aire** en cada tramo (impulsión y expulsión, del equipo a las rejillas;
  retorno, extracción y admisión, al revés): en el modelo, en el DXF de planta (capa RA_FLECHAS) y en las
  láminas.
- **Planos con cajetín** (botón nuevo, R, M): una lámina por planta en PDF vectorial y en DXF a escala de
  papel. Formato A3 a A0 y escala normalizada elegidos solos (1:100 o mayor si cabe), arquitectura de la
  plantilla recortada, conductos, marcas, flechas, leyenda (equipos, conductos, terminales) y cajetín de
  180 mm (obra, plano, nº, escala, empresa, fecha y firma alineada a la derecha). Empresa y autor, de las
  propiedades del documento o de `lamina` en la configuración.
- Con varios circuitos en el mismo plano, las marcas de tramo llevan el prefijo del circuito («I-T2»,
  «R-T2», «A-T2», «E-T2», «X-T2») y no se repiten. El recuperador se dibuja y se rotula una vez; en la
  leyenda, cada red sale con su nombre («Recuperador · Impulsión»).
- Láminas **como en CAD**: los conductos se dibujan con la planta vista desde arriba de sus sólidos 3D
  (doble línea a escala, codos, tacones, reducciones, derivaciones, embocaduras, aislamiento en discontinua,
  rejillas a su medida, registros y recuperador), sin el eje.
- Registros UNE-EN 12097: las rejillas, difusores y tomas cuentan como abertura de acceso (se desmontan;
  4.2.1, p. 6). Se quitan los registros de 4.4 que sobran: los de tramos a los que ya se llega desde otro
  registro o desde un terminal sin pasar de 7,5 m, un cambio de sección ni un giro > 45°, en cualquier
  sentido. Se mantienen los de equipos y componentes (4.3) y los de montantes.
- **Etiquetas al día solas**: tras cada recálculo, si el documento ya tiene etiquetas, se rehacen (se
  conserva lo movido u ocultado a mano).

## 0.59.0 — 2026-11-29

- **Panel de la red por pestañas** (doble clic en la red): Red, Conducto, Aislamiento, Cálculo y Estado (último
  cálculo y avisos). Solo enseña lo que aplica (el panel CLIMAVER solo con CLIMAVER, el aislante solo si el
  conducto va aislado, la compresión solo con flexible...), las listas con textos legibles y cada campo con su
  ayuda. Recoge las opciones nuevas (tipo de conducto, CLIMAVER, flexible, registros, criterio acústico).

## 0.58.0 — 2026-11-29

- **Codo de tacón** cuando no cabe el codo de radio entre los nudos (rectangular y CLIMAVER): garganta en
  escuadra y talón achaflanado, con la K del codo a inglete de SMACNA Duct Design 1990 tabla 14-10D y su
  corrección por Reynolds (nota 2, pp. 14.19-14.20), del lado seguro. Antes se reducía el radio hasta
  deformar la pieza (expulsión del ejemplo del recuperador).
- IFC: los tramos de panel CLIMAVER y los flexibles ya no llevan «Espesor_mm PENDIENTE» (espesor de chapa: no aplica).
- El sitio de cada codo descuenta la embocadura de la rejilla y, si el tramo acaba en otro codo, deja la
  mitad para él.

## 0.57.1 — 2026-11-29

- **UNE-EN 13403:2003** contrastada (conductos de planchas de material aislante): los 800 Pa de CLIMAVER son
  la presión del fabricante (la norma la ensaya a 2,5 veces, 4.2 p. 8); avisos de su apartado 5 (pp. 10-11):
  extracción de humos de cocina o laboratorio, aire fuera de -30 a 90 °C y montantes de lana mineral de más de
  10 m sin soporte adicional; puerta de acceso apta para limpieza con cepillos no metálicos (4.6, p. 9).

## 0.57.0 — 2026-11-29

- **Piezas de fibra CLIMAVER (Método del Tramo Recto)**, según el manual de montaje CLIMAVER 2026 de Isover:
  - codos con la K del ensayo de Isover (anexo III, tabla 2, p. 105): redondo 0,75 o de tres piezas 0,60
    (propiedad *CodoClimaver*); el de tres piezas se dibuja con sus dos ingletes (anexo III, p. 101);
  - reducciones con la relación 7 a 1 (p. 64); aviso si el tramo recto a la salida del equipo es menor de
    1,5 veces el lado mayor (p. 76);
  - piezas en 3D a medida exterior del panel, como los tramos; registros sobre la cara del panel;
  - registro UNE-EN 12097 en fibra como «puerta de acceso» (ventana con perfil en H y tapa encintada, pp. 83-85).
- Rugosidad de la lana de vidrio (0,9 mm) con su fuente: ASHRAE Duct Systems Design Guide 2019, pág. 20.
- Nombres del IFC: FreeCAD ya no renombra «T1 Ø315» a «T1 Ø316» cuando hay varias redes (etiquetas repetidas permitidas mientras se crea el BIM).
- Detalle DXF: el conducto CLIMAVER se rotula como panel, no como aislamiento.
- Ejemplo **ejemplo_climaver** (recuperador con sus cuatro redes en CLIMAVER Neto): FCStd, IFC, DXF, BC3 e imagen.

## 0.56.0 — 2026-11-29

- **Registros de inspección y limpieza UNE-EN 12097:2007** automáticos (propiedad *RegistrosLimpieza*,
  activa por defecto): salida del equipo y ambos lados de compuertas y componentes (4.3, pág. 10); cada
  7,5 m, segundo cambio de sección o de dirección > 45° y montantes (4.4, pág. 10). Abertura mínima de las
  tablas 1 (pág. 8) y 2 (pág. 9). Informe, partida BC3 (capítulo RA8, ud), placa 3D, capa DXF
  RA_DET_REGISTROS e IFC (IfcDuctFitting USERDEFINED «ACCESSPANEL»).
- **UNE-EN 16798-3:2025** contrastada con el texto: páginas de las tablas 15, 16 y 17; equilibrado AB con
  límites cerrados (≥ 1,15, ≥ 1,05…; la tabla 15 de la edición UNE trae las filas corridas: VERIFICAR);
  nueva fila del resumen con la clase ATC equivalente (tabla 23, pág. 55) frente a la mínima ATC 4 y la
  recomendada ATC 3 del anexo B.4.5 (pág. 66).

## 0.55.1 — 2026-11-28

- Botón **Flexible a difusores** (R, J) en la barra Trazado, con su icono: activa o quita la conexión flexible en
  las redes seleccionadas (o en todas) y recalcula; los avisos de longitud van a la vista de informe y a Avisos.

## 0.55.0 — 2026-11-28

- **Flexible (tipo Biflex) a difusores**: propiedad *FlexibleDifusores* de la red. Conexión circular desde
  el difusor por su ramal hasta 1,5 m (RITE IT 1.3.4.2.10.3, aviso si el tramo del difusor es más largo);
  pérdidas con ε 0,91 mm y el factor de compresión PDCF de la ASHRAE Duct Systems Design Guide 2019
  (fig. 2-3, pág. 34; *CompresionFlexible* 4 %), curvas del flexible con K 3,3 (pág. 35, lado seguro).
  Fuera de la medición de chapa; partida propia en ml y manguito por conexión (MetalAir manguito
  fibra/biflex); color propio; IFC FLEXIBLESEGMENT.
- Rugosidad del material «flexible» de 3,0 a 0,91 mm (ASHRAE «medium rough», pág. 20) con la compresión aparte.

## 0.54.0 — 2026-11-28

- **Exportar vista (DXF)** (R, Z): lo que ves en la vista activa, con su orientación y encuadre, a DXF
  R12 para GstarCAD/AutoCAD: contornos reales sin aristas ocultas (proyección del 3D), aislamiento en
  discontinua y capa propia, marcas numeradas y leyenda con los datos del cálculo (equipos,
  transformaciones, embocaduras, conductos con su aislamiento, terminales). Escala del detalle 1:20.
- **Eje de corte** (R, L): lo marcas tú con dos clics, con letra (A, B…) y sentido de vista
  (*InvertirVista*). Al exportar, cada eje saca su sección cortando los sólidos reales: chapa en línea
  gruesa, aislamiento rayado y notas con medida, caudal, velocidad y aislamiento de cada conducto.

## 0.53.0 — 2026-11-28

- **Embocaduras de rejilla** (`core/embocadura.py`): pieza de la cara del conducto a la boca de la rejilla
  o persiana cuando no coinciden. Largo por ángulo (30°, mín. 100 mm, criterio), ΔP SMACNA sumada al
  camino crítico, medición UNE 100716, 3D con aislamiento, IFC (IfcDuctFitting TRANSITION con su
  aislamiento) y puertos conducto → embocadura → rejilla. Sustituye a la «transformación a la rejilla»,
  que solo se medía cuando la rejilla no cabía.

## 0.52.1 — 2026-11-27

- **Transformación en la boca del recuperador**: el primer tramo de cada red toma la medida de la boca
  (propiedad *AjustarABocas*) y el cálculo pone la transformación circular/rectangular en el nudo siguiente,
  con su ΔP, medición, 3D, BC3 e IFC. El cuello son los primeros 300 mm (criterio) de la línea que sale de
  la boca, aunque sea un tramo recto largo.
- **Ampliaciones en impulsión con SMACNA 14-11A/B** (antes PENDIENTE): cónica circular o piramidal
  rectangular, C sobre la Pv de la sección pequeña; la transformación circular→rectangular, como piramidal.
- **Aislamiento también en codos, reducciones y tes** (3D y IFC: IfcCovering unido a su IfcDuctFitting);
  antes solo se dibujaba en los tramos rectos y las piezas quedaban desnudas.
- Imágenes del CI con sombreado por cara, sin las aristas de la triangulación.

## 0.52.0 — 2026-11-27

- **Recuperador dibujado con sus bocas**: caja del catálogo y cuatro cuellos (Ø o rectangulares) en su
  sitio (admisión y expulsión en el lado exterior, impulsión y retorno en el interior); propiedad *Bocas*;
  arranque de 600 mm en las bocas sin red para seguir trazando. Gira con el equipo.
- **Ejemplo `ejemplo_recuperador`** (CI, FreeCAD real): Luymar UR-2200-EC con impulsión y retorno con
  rejillas 20-DH, admisión y expulsión a persianas 210-TA; IFC con IfcAirToAirHeatRecovery e imagen.

## 0.51.0 — 2026-11-27

- **Recuperadores: RITE tabla 2.4.5.1** (IT 1.2.4.5.2) con la propiedad *HorasFuncionamiento*: eficiencia
  mínima y ΔP máxima por horas y caudal de aire exterior, comparada con la del fabricante.
- **ErP 1253/2014** (UVNR bidireccional 2018): eficiencia térmica ≥ 73 % y límite de SFPint cuando el
  fabricante lo declara (ARFIT: el SFPint declarado supera el límite → aviso para consultarlo).
- Catálogos completados con sus PDF: Luymar UR-EC eficiencia seca por modelo; S&P CAD-COMPACT medidas
  de 2500/3200/4500 (tabla pág. 56) y eficiencia de la tabla de rendimiento; ARFIT ECOEVO 3 bocas
  circulares ØD (plano pág. 135), SFPint, potencia, fugas y ruido (verificación ErP pág. 138).

## 0.50.3 — 2026-11-27

- Daikin FWD: la batería adicional del AF lleva la misma conexión que la principal, rosca macho
  3/4" (04-10) y 1" (12-18), según el plano dimensional 4TW60224-1A (antes 1/2" de la tabla web).

## 0.50.2 — 2026-11-27

- **Daikin FWD contrastado con el databook ECDEN11-400, el folleto ECPEN17-497 y el catálogo
  2026**: conexión principal 3/4" (04-10) y 1" (12-18) confirmada en tabla y plano; velocidad
  media (caudal y potencias); calor del AF a 65/55 °C (no 70/60). El informe del fancoil da la
  temperatura del agua de calor y la conexión de cada batería.

## 0.50.1 — 2026-11-27

- **Daikin FWD-AT completo** (2 tubos, 04-18): caudal y presión disponible a velocidad baja y
  alta, frío total y sensible, calor (agua 45/40 °C), caudal de agua y ΔP, ruido, consumo,
  medidas y peso (daikin.eu). Sin datos PENDIENTE en el catálogo.
- **Conexiones de agua FWD** corregidas a 3/4" (04-10) y 1" (12-18) según el catálogo Daikin
  EPCE04-25A; la tabla web pone 1/2" en 12-18 (errata). Desagüe Ø16 mm.

## 0.50.0 — 2026-11-27

- **Catálogo de fancoils Daikin FWD** (`catalogs/fancoils/daikin_fwd.json`): FWD-AF 4 tubos
  (04-18) completo de daikin.eu; FWD-AT 2 tubos con caudal alto y presión disponible (resto
  PENDIENTE). Propiedad *CatalogoFancoil*; el cálculo elige velocidad y da el agua de la batería.

## 0.49.0 — 2026-11-27

- **Perfiles**: red de aire, tuberías de agua y tuberías de gas (barra «Perfil» con desplegable
  y menú RedAire → Perfil). Cada perfil enseña sus barras; las comunes (Perfil, Edificio,
  Documentos, BIM) siempre. Se recuerda el último. Agua y gas: herramientas en preparación.

## 0.48.0 — 2026-11-27

- **Fancoil** (R, K): botón e icono propios; origen de su red con caudal nominal y presión
  disponible del fabricante por velocidad (V1-V3); elige la velocidad más baja que cumple o
  avisa (PENDIENTE sin datos). Fila en el resumen del informe.

## 0.47.0 — 2026-11-27

- **Consultar** (R, S): clic en un tramo, pieza o rejilla → ficha de cálculo con sus avisos, en
  el panel (como «consultar resultados» de EasyDuct). Núcleo en `core/inspect.py`.
- **Mostrar/ocultar avisos** (R, W): marca roja en cada elemento con avisos; se rehacen al
  recalcular.
- **Etiquetas**: las movidas u ocultadas a mano se conservan al rehacerlas (y en el DXF).
- Iconos de Consultar y Avisos en la barra Cálculo.

## 0.46.0 — 2026-11-27

- **Rejillas con imán** (R, G), como EasyDuct: la rejilla sigue al ratón y se pega a la cara
  lateral, de arriba, de abajo o al final libre del conducto; se desliza en pasos de 50 mm y se
  pinta verde/ámbar/rojo según las reglas (medida que cabe en la cara, solape con otras rejillas,
  recto desde la pieza anterior). Clic la pone con su cuello y conectada; R gira, T arriba/abajo,
  Retroceso deshace, Esc termina y calcula. Núcleo en `core/magnet.py`.
- Cálculo: rejilla en la cara de **arriba o abajo** de un conducto rectangular (cuello
  vertical): su lado transversal se limita por el **ancho** del conducto − 50 mm.

## 0.45.1 — 2026-11-27

- Botón **Colocar difusores** (R, H) con su icono (difusor de techo con plenum); «Colocar
  rejillas» crea ahora rejillas (antes el tipo por defecto era difusor). Icono del difusor en el
  árbol, y de pérdida adicional y recuperador con sus iconos nuevos.

## 0.45.0 — 2026-11-27

- **Iconos nuevos**: uno propio para cada comando (23), con estilo común (conducto de chapa,
  aire en azul, acción en naranja, insignia de la acción); generados por `tools/make_icons.py`.
- **Barras por grupos** como la cinta de EasyDuct: Edificio, Trazado, Cálculo, Documentos y BIM
  (y submenús iguales en el menú RedAire).
- Atajos nuevos: R, N red · R, Q equipo · R, G rejillas · R, V resultados · R, A actualizar ·
  R, B modelo BIM · R, I IFC · R, X BC3.

## 0.44.0 — 2026-11-26

- **Criterio acústico**: velocidad máxima por tramo según el NC/RC de la sala y dónde va el
  conducto (tabla 3-1 de la guía ASHRAE *Duct Systems Design Guide*, 2019): troncal 100 %,
  ramales 80 %, ramales finales 50 %; rectangular/circular. Propiedades *CriterioNC* y
  *UbicacionConducto*; columnas «v máx» y «Límite de velocidad» en los tramos y fila en el resumen.

## 0.43.0 — 2026-11-26

- Etiquetas en **modo leyenda** (por defecto): en planta solo marcas (T3, R-01, equipo) y una
  leyenda a la derecha de la red con equipos, conductos y terminales (los iguales agrupados);
  en el modelo y en el DXF (capa RA_LEYENDA). `etiquetas.modo = "completo"` para el modo anterior.

## 0.42.0 — 2026-11-26

- **Etiquetas y plano DXF** (R, E): textos en el modelo con medida, caudal y velocidad de cada
  tramo, montantes, terminales (nombre, modelo, medida, caudal) y equipo; DXF R12 por planta con
  ejes, contorno, símbolos y textos en las coordenadas del plano de arquitectura (se inserta
  como referencia en 0,0). Plantillas configurables (`etiquetas`).

## 0.41.0 — 2026-11-26

- Medición de aislamiento y CLIMAVER a elegir: **UNE 92315:2022 con piezas** (por defecto) o
  **entre ejes** sin piezas (como CYPE), propiedad *MedicionAislamiento*.
- **Merma del panel** CLIMAVER (*MermaPanel*, 10 % por defecto) en el rendimiento del recurso y
  en el despiece, no en la medición.
- **Cinta CLIMAVER** en la descomposición (1,5 m/m², criterio de CYPE; rollos de 50 m a PVP
  Isover 2026: 360, Neto, STAR).
- Capítulo RA1 del BC3: «Conductos rectangulares» (chapa o lana mineral).

## 0.40.0 — 2026-11-26

- **Medición UNE 92315:2022** (criterios de medición del aislamiento de conductos), siempre por
  la cara exterior del aislamiento:
  - CLIMAVER (cap. 3): tramos por su eje y piezas: codo por la cara exterior (L1+L2+L3),
    reducción con la sección mayor en toda la pieza, ramal hasta la cara del principal.
  - Aislamiento de chapa (cap. 4): **corregido**, antes se medía por la superficie del
    conducto y ahora por la exterior del aislamiento; codos por el arco mayor, reducciones
    (Pm·L)·1,4, ramal hasta el eje.
  - Las piezas salen como líneas propias en el BC3 y suman en despiece e informe. Criterios
    propios marcados: largo de reducción, radio de codo, lado que atraviesa el ramal (el ancho).
  - Sin aplicar aún: pantalón ×1,4, cajeados y recargo del 40 % en superficies irregulares.

## 0.39.0 — 2026-11-26

- **Conducto CLIMAVER** (Isover) como tipo de conducto, con producto (Neto, Plus R, A2 Neto,
  A2 Plus, APTA, A2 APTA, STAR): cálculo con medida interior y rugosidad de panel; avisos de
  18 m/s, 800 Pa, exterior (STAR) y RITE con λ 0,032; soportes (perfil U 15x25 + varilla M4,
  2,40/1,80/1,20 m) y refuerzos según el manual de montaje CLIMAVER 2026; medición por la cara
  exterior (UNE 92315 según el manual); BC3 valorado con la lista Isover febrero 2026
  (`tarifa_paneles`); panel en el despiece; IFC con producto, espesor, λ, reacción al fuego y
  medida exterior.
- PENDIENTE: UNE 92315 (comprobar la medición), piezas especiales a medida exterior en 3D,
  cinta/cola/perfiles sin valorar.

## 0.38.0 — 2026-11-26

- **Precios MetalAir de conducto circular preaislado** (tarifa 2026, pp. 22-29 del PDF):
  pared doble galva-galva / inox-galva / inox-inox con manguitos o cierre rápido, y aislado
  interiormente con espuma de 10 y 20 mm. Partida del conducto con su tipo y recurso a PVP con
  el descuento como factor; fila por cámara (D − d)/2 (criterio, VERIFICAR) y reglas de la tarifa
  (Ø < 200 como Ø200; 20 mm desde Ø250). Piezas (codos, tes, manguitos, tapas) ya en el JSON.
- Red: propiedades *ParedDoble* y *UnionPreaislado*.
- Extractor de la tarifa: números de 4 cifras sin punto de millar y fuera la fila basura «2» del tubo.
- PENDIENTE: pared doble galva-galva con cierre rápido (p. 25) trae filas «300-350» y
  «350-400» (en inox son 300/355 y 355/400): ¿errata?

## 0.37.0 — 2026-11-26

- **Aislado por dentro**: el cálculo usa la sección libre (nominal − 2·espesor) para velocidad,
  fricción y piezas, y la rugosidad del forro (espuma elastomérica 0,9 mm VERIFICAR); el
  conducto nominal sale mayor que sin aislar.
- **Aislamiento en BIM**: cada tramo recto aislado lleva su capa 3D (exterior, entre chapas o
  interior) exportada como **IfcCovering INSULATION**, unida a su IfcDuctSegment con
  IfcRelCoversBldgElements, en el sistema del circuito, con Pset RedAire_Calculo (Cubre,
  Posicion, MaterialAislante, Espesor, λ, densidad, superficie) y Qto_CoveringBaseQuantities.
  Nueva categoría de color «aislamiento» y especificación en el IDS.
- Ejemplo de CI `ejemplo_conducto_aislado` (IFC validado + IDS + PNG).
- Pendiente: aislamiento en codos, tes y reducciones; precios MetalAir de pared doble y aislado
  interior.

## 0.36.0 — 2026-11-25

- **Tipo de conducto** en la red: sin aislar, chapa + aislamiento exterior, pared doble
  preaislado, aislado por dentro; con aislante (λ y densidad representativos, VERIFICAR con la
  ficha), espesor (0 = mínimo RITE), ubicación interior/exterior y «aire tratado».
- **RITE IT 1.2.4.2.2**: espesor mínimo 30 mm interior / 50 mm exterior (λ 0,040, ≤ 70 kW), con
  corrección por conductividad (IT 1.2.4.2.1.2, plana y cilíndrica); aviso si la impulsión de
  aire tratado va sin aislar o con menos espesor.
- El **peso del aislamiento** (y de la segunda chapa en pared doble) entra en la carga de los
  soportes en lugar de la hipótesis fija de SMACNA (4,89 kg/m²).
- Aislamiento exterior medido en m² (superficie exterior del conducto, criterio): capítulo
  **RA7 Aislamiento** del BC3, resumen y lista de materiales.
- Pendiente (siguientes pasos): efecto del aislamiento interior en la sección libre y la
  rugosidad, dibujo 3D, IfcCovering en el IFC y precios MetalAir de pared doble/aislado interior.

## 0.35.0 — 2026-11-25

- **Soportes de conducto rectangular** (antes PENDIENTE), SMACNA HVAC Duct Construction
  Standards 2005: pares de varillas o flejes por semiperímetro y separación (tabla 5-1M; columna
  de separación igual o mayor, máximo 3 m) y perfil del trapecio por largo y carga (5-3M), con su
  carril (strut) equivalente (5-4M).
- **Comprobaciones UNE-EN 12236** en todos los soportes (rectangular y circular): carga de
  cálculo de cada anclaje ×3 (7.1), varilla o fleje ×1,5 frente a su carga admisible (7.2) y
  flecha del trapecio ≤ 0,4 % entre varillas (7.2; el perfil elegido ya la cumple). La carga que
  la norma pide sumar sin dar número (persona de mantenimiento, componentes, cargas exteriores, 6)
  se pone por red en *CargaAdicionalSoporte* (kg).
- Nueva tabla **Soportes** en el informe; partidas de soporte de trapecio en el BC3 (capítulo
  RA4) y en la lista de materiales del despiece.

## 0.34.0 — 2026-11-25

- **Largo de la pieza recta rectangular según la unión**: vaina 1,25 m, perfil integral 20
  1,36 m, perfil 30 1,31 m (valores de catálogos de fabricantes; ni la UNE 100716 ni ANFACA lo
  fijan). Se cambia por obra en la red (*LargoPiezaRect*, 0 = según la unión).
- **Troceo como en taller**: piezas enteras + una pieza de ajuste con el resto; si el resto es
  menor de 0,30 m se junta con la última pieza y se parten en dos iguales (antes, piezas iguales
  de hasta 1,50 m). Cambia la medición UNE 100716 y el despiece.

## 0.33.0 — 2026-11-25

- **Colocar la plantilla DXF** de cada planta (panel *Plantas y plantillas*), como en EasyDuct:
  - **Origen: 1 clic** en un punto de referencia (el mismo pilar o esquina en todas las plantas):
    va a 0,0 y las plantas quedan alineadas.
  - **Escala: 2 clics** sobre dos puntos de distancia conocida y la medida real.
  - **Alinear con X: 2 clics** sobre una línea que tiene que quedar horizontal (giro).
  - **Mover: 2 clics** (desde, hasta) para desplazar la plantilla.
  - Los valores (escala, giro, desplazamiento, origen) se ven y se pueden teclear; se guardan en
    la planta y se aplican al volver a leer el DXF.

## 0.32.0 — 2026-11-25

- **Despiece de taller y lista de materiales** (R, F): HTML para imprimir y CSV para Excel.
  - Lista de materiales: chapa por material y espesor (m² y kg), tubo helicoidal por Ø (ml,
    tubos enteros y trozos), piezas circulares, manguitos tubo-tubo (criterio), cuelgues,
    rejillas/difusores y compuertas.
  - Despiece: cada pieza con **marca** (I/R/E/A/X + nº de red + nº de pieza), medidas, ángulo y
    radio de codos, gajos, espesor, unión, largo real, chapa y peso; y agrupado por piezas iguales.
- Medición UNE 100716: **la reducción del tronco rectangular tras una te ya se mide** (faltaba;
  el BC3 de rectangular sale con algo más de m²).

## 0.31.0 — 2026-11-25

- **Montantes entre plantas**: en *Trazar conducto*, «Montante hasta esta planta» sube o baja a la
  altura de instalación de la planta elegida. Al pinchar el extremo de un conducto o montante de
  otra cota, se llega en horizontal hasta su vertical y se baja o sube en montante: nunca un
  tramo inclinado.
- Trazando ya no se engancha al interior de un conducto de otra cota (evita uniones sin querer
  con la planta de abajo). Empezar un ramal pinchando un conducto sigue adoptando su cota.
- La Planta de una red que ocupa varias plantas queda vacía (la que escribas a mano se respeta).

## 0.30.0 — 2026-11-25

- **Plantas y plantillas DXF** (R, P), como el panel «Edificio» de EasyDuct: cada planta con su
  cota de suelo, altura del eje de los conductos y de la cara de los terminales; importar el DXF
  de arquitectura de cada planta (capas a elegir, unidades de $INSUNITS o forzadas, origen
  común) como plantilla gris a su cota. *Activar* una planta fija las alturas de *Trazar
  conducto* y *Colocar terminales* y deja visible solo su plantilla.
- Lector DXF propio (`core/dxf.py`, sin dependencias): LINE, LWPOLYLINE con arcos, POLYLINE,
  ARC, CIRCLE e INSERT de bloques anidados (escala, giro, simetría, matrices). Avisa de lo que no
  dibuja (textos, cotas y sombreados se ignoran) y del DXF binario. Los DWG hay que guardarlos
  como DXF.
- Las plantillas nunca se toman como eje de conducto. Una red con todas sus líneas en una planta
  toma su nombre (desglose del BC3 por planta).

## 0.29.0 — 2026-11-25

- **Circuito al dibujar**, como en EasyDuct: *Trazar conducto* y *Colocar terminales* piden el
  circuito (impulsión, retorno, extracción, admisión, expulsión). Cada línea lo guarda
  (propiedad `RedAireCircuito`) y se pinta de su color; los cuellos y ramales heredan el del
  conducto.
- Una red automática por circuito: los conductos de impulsión y de retorno **nunca se unen**
  aunque se toquen, y el trazado solo engancha a conductos del mismo circuito.
- *Terminales en conducto* y *Colocar terminales* solo ofrecen rejillas y difusores del tipo del
  circuito (22-5, 20-45-H… en retorno; 20-DH, DF-RO… en impulsión).
- Documentos antiguos: su red automática sigue tomando sus líneas y las nuevas de su tipo.

## 0.28.0 — 2026-11-25

- Informe: **listado por recorridos** como el de EasyDuct: del ventilador a cada terminal, el
  camino crítico primero, pieza a pieza (tramo recto, codo, transición, te, pérdida localizada y
  terminal) con su tabla SMACNA y la **ΔP acumulada hasta el final**. Los recorridos siguientes
  empiezan donde se separan de los ya listados.

## 0.27.0 — 2026-11-25

- **Terminales en conducto** (R, R): con el conducto seleccionado se ponen de golpe N rejillas en
  su lateral (con cuello) o N difusores en el falso techo, repartidos con márgenes y lado
  (alterno, izquierda, derecha, ambos), ya conectados a ese conducto. Como en EasyDuct.
- **Calcular e informe** (R, C): calcula todas las redes y abre un informe HTML con el listado de
  tramos con el camino crítico primero, piezas, terminales y mediciones UNE 100716/100717.
- Atajos de teclado: R, T trazar · R, R terminales en conducto · R, D calcular · R, C informe.

## 0.26.0 — 2026-11-25

- **Redes de retorno, extracción y admisión con las tablas de flujo convergente de SMACNA 1990**:
  tes con 14-13 (A, B, C, D; antes se usaban las de impulsión 14-14) y las reducciones, que en el
  sentido del aire son ampliaciones, con 14-11A/B (antes 14-12A). Codos sin cambios.
- Aviso (no validado) si la rejilla es de un catálogo de impulsión en una red de retorno, o al revés.
- La distancia mínima de rejillas a piezas solo se comprueba en impulsión y expulsión.

## 0.25.0 — 2026-11-25

- **Distancia mínima de rejillas a piezas**: aviso si el recto antes de una rejilla (lateral,
  frontal o 21-SVC) desde un codo, te, reducción o compuerta es menor que 1,5 × el lado mayor del
  conducto (criterio RedAire, configurable en `rejillas.dist_min_piezas`). No cambia el estado del
  cálculo; sale en Colocación y en los avisos.
- El cuello de rejilla lateral solo se aplica si sale de una te (no tras un codo).

## 0.24.0 — 2026-11-25

- **Reglas de colocación de rejillas de pared en conducto rectangular** (criterio RedAire, ninguna
  norma lo fija; columna «Colocación» en Terminales):
  - **Lateral** (cuello corto perpendicular al conducto): alto de la rejilla ≤ alto del conducto − 50 mm.
  - **Frontal** (al final de un tramo): la rejilla se adapta al conducto; se elige la medida que
    cumple caudal y LwA (sin extrapolar) y mejor encaja en la cara, girada si hace falta. Si
    ninguna cabe: aviso (no validado) y transformación medida por UNE 100716.
- El cuello de rejilla solo se aplica si sale del lateral (perpendicular); en línea es frontal.
- Cuello de rejilla medido como injerto recto (antes como ramal con codo, que no cabía en 0,45 m).

## 0.23.0 — 2026-11-25

- **Rejillas en el lateral de conductos rectangulares**: el tramo corto (≤ 1 m) que acaba en una
  rejilla de pared de catálogo (KOOLAIR 20-DH, 20-SH...) se hace de la medida nominal de la
  rejilla (cuello sin reducción, criterio RedAire), igual que el ramal de un difusor con plenum.
- Nuevo ejemplo de la CI `ejemplo_rect_rejillas` (IFC y PNG): conducto rectangular con rejillas
  20-DH en los dos laterales.

## 0.22.1 — 2026-11-25

- Tarifa MetalAir 2026: erratas confirmadas. Reducción 315/300 corregida a 53,37 € (el PDF dice
  553,37); codos de 30º y 60º de Ø100 a Ø200 quedan sin precio hasta tener el correcto.

## 0.22.0 — 2026-11-25

- **BC3 con precios de la tarifa MetalAir 2026**: tubo helicoidal galvanizado (€/ml por Ø y
  espesor), compuertas de regulación circulares y abrazaderas, como recurso del fabricante a
  **PVP** con el **descuento como factor** de la descomposición (visible y recalculable en
  Presto). Descuento en la configuración (`tarifa.descuento_pct`, por defecto 0 %).
- Tablas extraídas del PDF a `catalogs/tarifas/metalair_2026.json` (codos, tes, injertos,
  reducciones, tes de reducción, tapas, manguitos, abrazaderas...) con `tools/extraer_tarifa_metalair.py`.
- Las partidas circulares se separan por espesor. Las notas internas (tarifa, descuento) van en
  el recurso, no en el texto de la partida.

## 0.21.1 — 2026-11-25

- **UNE-EN 1507:2007 contrastada con la norma** (tabla 1 confirmada); el Resumen da las condiciones
  del ensayo de estanquidad rectangular (5.2) separadas de las de circular (UNE-EN 12237).
- Corregido: codos rectangulares en montante dibujados a inglete sin necesidad (se comparaba el
  radio con el lado mayor y no con el lado en el plano del codo).

## 0.21.0 — 2026-11-25

- **UNE-EN 1505**: el dimensionado rectangular usa solo los pares de lados de la tabla 1 de la
  norma (opción "paso 50" para fabricación libre). Codos rectangulares con radio interior mínimo
  de 100 mm (figura 3) en dibujo y medición.

## 0.20.0 — 2026-11-25

- **UNE-EN 1506:2007**: serie de diámetros de la norma (fuera 90, 112, 140, 180, 224 y 280, que
  no son de la norma); codos circulares con R = D (tabla 3); reducciones circulares con el largo
  del cono de 5.4.5 y los solapes de la tabla 2, en dibujo y medición.
- **UNE-EN 13180**: aviso si un flexible no es circular de Ø63 a Ø630.

## 0.19.1 — 2026-11-25

- **UNE-EN 12237:2003 contrastada con la norma**: clases y límites de fuga confirmados; el Resumen
  añade la superficie mínima a ensayar in situ y las condiciones del ensayo (7.1.1, 7.2.1).

## 0.19.0 — 2026-11-25

- **UNE-EN 16798-3:2025**: SFP del ventilador con su categoría (tablas 16 y 17) si se da la
  potencia absorbida (nueva propiedad *PotenciaAbsorbida*); cota superior con la potencia nominal
  del motor de catálogo. El recuperador indica su **categoría de equilibrado AB** (tabla 15) en
  lugar del criterio propio del 10 %.

## 0.18.0 — 2026-11-25

- **Medición UNE 100717:2013 contrastada con la norma**: fórmulas y mínimo 1 ml confirmados;
  cuerpos de te e injertos quedan como criterio de fabricación (la norma no los fija).
- Nuevo: **injerto plano** (circular sobre rectangular) = 1 ml (4.13); **tapas** en extremos con
  rejilla de conducto: 1 ml en circular (4.15) y (A+B)·0,8 m² en rectangular (UNE 100716 3.14);
  **transformaciones de más de Ø1250** con el Ø equivalente de 4.18.

## 0.17.1 — 2026-11-25

- **Medición UNE 100716:2012 contrastada con la norma**: fórmulas, UT, mínimo 1 m² y desarrollo
  exterior del codo confirmados; lo que la norma no fija queda como criterio de fabricación.
- Nuevo: **transformación rectangular ↔ circular** medida en m² según 3.13 (antes salía como
  reducción circular en ml).
- Nuevo: el ramal circular que sale de un conducto rectangular (difusores con plenum) se mide como
  **injerto** (VERIFICAR con UNE 100717) y no como te circular.

## 0.17.0 — 2026-11-25

- **Colores por tipo**: difusores en naranja, rejillas en azul, tomas exteriores en verde,
  compuertas en rojo, equipos en azul oscuro y conductos en gris, en la vista de FreeCAD, en el
  modelo BIM y en el IFC (IfcSurfaceStyle por tipo). Configurables (`colores`).

## 0.16.2 — 2026-11-25

- Corregido: el ramal de un difusor con plenum salía con el Ø del dimensionado (p. ej. Ø180) y no
  casaba con la boca del plenum (Ø199). Ahora el ramal exclusivo del difusor va con el Ø comercial
  de la boca (Ø200), indicado como «boca plenum» en *Tramos* y en el IFC.

## 0.16.1 — 2026-11-25

- Codos que no caben con radio (desnivel corto entre conducto y boca de plenum): se dibujan a
  inglete en lugar de fallar, y al conectar se avisa de que no caben dos codos normales.
- CI: ejemplo de muestra (oficina con 6 difusores DF-RO, compuerta y rejilla 21-SVC) en IFC e imagen.

## 0.16.0 — 2026-11-25

- **Difusores DF-RO, DF-RA y DF-RQ con su plenum de catálogo** (PDL-RE, guía de selección técnica
  KOOLAIR): caja A×B×D, boca lateral ØC y placa E×E en 3D, en el IFC y al conectar. El ramal llega
  en horizontal a la boca del plenum, como en obra; si no cabe, por arriba.

## 0.15.0 — 2026-11-25

- **Colocar y conectar terminales**: pinchas difusores o rejillas en el falso techo y cada uno se
  conecta solo al conducto más cercano (te, ramal y bajada), como «Conectar en» de Revit. En los
  difusores de catálogo la placa queda en el punto pinchado. Retroceso deshace.
- **Conectar terminales seleccionados**: lo mismo para terminales ya colocados fuera de la ruta.
- Lógica en `core/connect.py` (probada sin FreeCAD).

## 0.14.0 — 2026-11-25

- **Trazar conducto**: nueva herramienta para dibujar la red con el ratón, al estilo de 3skeng:
  altura de trabajo, alineación automática con X/Y, longitud tecleada, montantes con U/D, te al
  pinchar en mitad de un conducto, deshacer, y cálculo al terminar. Lógica en `core/route.py`.

## 0.13.0 — 2026-11-25

- **ΔP de compuertas con SMACNA 1990 Tabla 14-18**: en las de regulación y motorizadas, método
  mariposa (circular o rectangular), mariposa de perfil aerodinámico, lamas paralelas u opuestas,
  con ángulo de cierre y nº de lamas. La K y su fuente salen en *Piezas* y en el IFC. Cortafuegos,
  cortahumos y antirretorno siguen con la ΔP del catálogo.

## 0.12.0 — 2026-11-25

- **Compuertas**: la pérdida adicional tiene *Tipo* (genérica, compuerta de regulación,
  motorizada, cortafuegos, cortahumos, antirretorno) y *Longitud* de catálogo. La compuerta se
  dibuja en el conducto, va al IFC como **IfcDamper** con su tipo predefinido y puertos, y al BC3
  en el capítulo **RA6 Compuertas** (ud por tipo y sección). La ΔP es la del catálogo.
- **IFC más completo**: cada elemento en su **planta** (IfcBuildingStorey); datos estándar IFC4
  (Qto_DuctSegmentBaseQuantities, Pset_AirTerminalOccurrence, Pset_ManufacturerTypeInformation);
  se quitan las propiedades auxiliares de puertos.
- **IDS 1.0** `docs/ids/redaire.ids` con lo que debe llevar el IFC; se comprueba en las pruebas y
  en la CI con FreeCAD real.
- Corregido: un codo circular de 45° (2 gajos según SMACNA C-7) daba error al buscar su K en la
  tabla 14-10B; ahora usa la columna equivalente por ángulo de junta (HIPÓTESIS indicada).

## 0.11.1 — 2026-11-22

- Rejillas para conducto circular (21-SVC/21-DVC) dibujadas con las dimensiones de su ficha:
  marco curvado al Ø del tubo con pestañas, largo L+30, cuerpo L−5 × H−5 metido en el tubo con
  fondo 25/43 mm, lamas verticales (y segunda fila en la de doble deflexión).
- La tapa del final del tubo queda perpendicular al eje del conducto.

## 0.11.0 — 2026-11-22

- **Rejillas y difusores en 3D** con la medida de catálogo (seleccionada o fija): rejilla con
  marco y lamas en el extremo del conducto; 21-SVC/21-DVC sobre el lateral del tubo circular con
  tapa final; difusores rotacionales con placa y cuello bajo el conducto. Entran en el compuesto
  de la red y en los componentes BIM (Air Terminal).
- El objeto Terminal ya no dibuja el disco naranja: queda un marcador pequeño para seleccionarlo.

## 0.10.0 — 2026-11-22

- **Puertos IFC**: IfcDistributionPort en cada boca, con el sentido del aire, conectados con
  IfcRelConnectsPorts (tramos, codos, reducciones, tes, terminales, ventilador y recuperador).
- La **te** es pieza propia en 3D y en BIM (IfcDuctFitting JUNCTION), con la longitud de la
  UNE 100717.

## 0.9.0 — 2026-11-22

- **Modelo BIM**: *Generar modelo BIM* crea por circuito componentes con tipo IFC (tramo, pieza,
  terminal, ventilador, recuperador) y el Pset RedAire_Calculo con los datos de cálculo.
- **Exportar IFC…**: IFC4 con un IfcDistributionSystem por circuito y el tipo predefinido de cada
  pieza. Validado con FreeCAD real e IfcOpenShell.

## 0.8.0 — 2026-11-22

- **Piezas 3D**: codos (radio SMACNA), reducciones/transiciones y derivaciones; los tramos se
  recortan para que todo case. Montantes rectangulares con la sección girada por el codo.
- La CI prueba la geometría con FreeCAD real (OpenCascade) y publica imagen y STEP de control.

## 0.7.0 — 2026-11-22

- **Ventilador de catálogo** en cada red: S&P CVHT (rpm por semejanza, de 50 en 50) y S&P CHGT
  (ángulo de álabe, motor de la tabla ErP, filtro por 300/400ºC/2h). Selección automática de
  modelo y ajuste; resultado en Resumen, pestaña Equipos y BC3.

## 0.6.0 — 2026-11-22

- **Recuperador de calor**: une las redes de impulsión, admisión, retorno/extracción y expulsión y
  comprueba cada ventilador frente a sus dos redes en serie (Pa necesarios, disponibles y margen),
  con selección automática del modelo, aviso de desequilibrio y de obligación de recuperar (RITE).
- Catálogos: Luymar UR-EC, ARFIT ECOEVO 3 y S&P CAD-COMPACT (curvas leídas de los PDF).
- Pestaña **Equipos** en resultados y capítulo **Equipos** en el BC3.

## 0.5.0 — 2026-11-22

- Etiquetas de circuito en cada red: tipo (impulsión, retorno, extracción y ahora también
  admisión y expulsión), planta/zona y nombre del circuito.
- Mediciones BC3 de todas las redes del documento juntas, con la medición de cada partida
  **desglosada por circuito** y subtotal de cada uno.
- Varios circuitos en el mismo documento: las líneas de una red creada con selección ya no
  las recoge la red automática; *Calcular* crea una red automática para las líneas sueltas.

## 0.4.0 — 2026-11-22

- Botón **Mediciones BC3…**: exporta a FIEBDC-3 para Presto 8.8 (conductos UNE, rejillas y
  cuelgues, sin precios). También por línea de comandos: `--bc3 salida.bc3`.
- Código comentado entero (docstring en cada función) y documentación para seguir el proyecto:
  arquitectura, reglas de cálculo con fuentes, ADR, caso de validación calculado a mano,
  backlog, CONTRIBUTING, AGENTS.md (instrucciones para IA), plantillas de Issues y PR.
- CI en Linux y Windows. Licencia GPL-3.0-or-later.

## 0.3.1 — 2026-11-22

- Instalador para Windows: Instalar_RedAire.exe (en cada release de GitHub).

## 0.3.0 — 2026-11-22

- Pérdida de carga adicional: elemento con Pa fijos en cualquier punto de la ruta.
- Medidas fijas: se editan en la pestaña Tramos (doble clic en Sección).
- Actualizar resultados (sin redimensionar) y Dimensionar todo de nuevo, como en EasyDuct.

## 0.2.0 — 2026-11-22

- Flujo directo: dibujas la ruta, colocas rejillas (en un extremo o a mitad de tramo) y calcula solo.
- Si no colocas ventilador, el equipo va al único extremo libre sin rejilla.
- Menú RedAire → Ayuda y versión.
- Menú RedAire → Buscar actualizaciones: descarga e instala la última versión publicada.

## 0.1.0

- Primera versión: trazado, dimensionado, piezas SMACNA, catálogos KOOLAIR, espesores DCS 2005,
  mediciones UNE 100716/100717 y estanquidad UNE-EN 1507/12237.
