# Hoja de ayuda de RedAire

Resumen de bolsillo. La ayuda completa está en la pestaña *Ayuda completa*.

## Ayuda «?» dentro de RedAire
**? ¿Qué es esto?** (primer botón de la barra Inicio, R, 1): pulsa «?» y luego cualquier botón de RedAire o un paso
del panel Pasos; sale su ficha: qué hace, cómo se usa, dónde está, qué norma aplica (con su apartado) y qué es
criterio propio de RedAire. La misma ventana tiene buscador y la lista de herramientas por barra. Los cuadros y
paneles de RedAire llevan su propio botón «?» o «Ayuda» con la ficha de esa herramienta. Esc sale del modo «?».

## Asistente Claude (barra Inicio, R, 0)
**Asistente Claude**: abre a la derecha un chat con Claude que mira el proyecto abierto. Pregúntale en tu idioma:
«¿qué me falta para terminar?», «¿por qué el tramo T3 da aviso?», «¿cómo pongo un montante entre plantas?». Lee
el estado (ambiente, plantas, equipos, redes, pasos hechos y pendientes), los resultados y los avisos, y te dice
qué botón pulsar con su nombre. **Antes de cambiar nada pregunta**: si quiere recalcular o abrir una herramienta,
sale «¿Lo hago?» en FreeCAD y puedes decir que no. Lo que haga se deshace con Ctrl+Z. No inventa datos: si RedAire
dice PENDIENTE o VERIFICAR, te lo dice igual.

La primera vez pide dos cosas: instalar la biblioteca «anthropic» (oficial de Anthropic, se instala sola en la
carpeta de FreeCAD del usuario) y la **clave de la API de Claude** (console.anthropic.com → API keys; botón
«Clave…»). La clave se guarda solo en este equipo, en las preferencias de FreeCAD, nunca en el proyecto. El uso de
la API se paga aparte en la cuenta de Anthropic. «Nueva conversación» borra lo hablado.

**Conectar con Claude Desktop / Claude Code** (casilla del panel): deja que Claude Desktop o Claude Code usen las
mismas herramientas sobre el documento abierto, por MCP. FreeCAD escucha solo en este equipo (127.0.0.1) y ofrece
añadir «redaire» a la configuración de Claude Desktop (guarda copia .bak); hay que cerrar y abrir Claude Desktop.
Para Claude Code sale la línea `claude mcp add redaire -- …`. También aquí FreeCAD pregunta antes de cambiar nada.

## Flujo de trabajo

1. **Plantas** (R, P): sin plantas se abre el **Asistente de plantas**, que pregunta en orden cuántos sótanos (y
   plantas) hay, la cota del suelo y la altura libre de cada uno y el plano de cada uno. Si no sabes la altura
   libre, marca «No la sé»: se estima con las cotas (suelo de encima − forjado de 300 mm), queda marcada como
   estimada y *Comprobar CTE* la deja PENDIENTE (mínimo 2,20 m; garajes de Madrid 2,30, puntualmente 2,10 bajo
   conductos). Cada plano se carga a la cota de su planta y, si cambias la cota, el plano va con ella. El eje de los
   conductos se pone dentro de la altura libre de cada planta. *Añadir planta* y *Cargar plano* también preguntan
   dónde (sótano), la cota y la altura libre.

   **Alinear solas las plantas** (panel Plantas, barra Edificio y paso de Pasos; vale igual desde RedAgua): con dos planos o
   más, busca los **pilares** que se repiten y dice cómo cuadrar cada planta con la de referencia, aunque un plano venga
   desplazado, girado o en otras unidades. Comprueba con ascensores, escaleras y patinillos. Ves las dos plantas superpuestas,
   cuántos pilares coinciden y la separación en milímetros; solo se mueven las marcadas, con un solo Ctrl+Z.
   - **Ya cuadra**: no hay nada que mover. **Clara**: viene marcada. **Dudosa**: hay pocos pilares, dos colocaciones casi
     iguales o los ascensores no dicen lo mismo que los pilares; elige la colocación en la tabla.
   - **Marcar el mismo punto en los dos planos**: dos clics, y RedIFC lo afina con los pilares de alrededor.
   - Lo ya dibujado no se mueve con el plano: hazlo antes de dibujar. Si una planta ya tiene cosas, no viene marcada.
   - Las vigas no se usan (cambian de una planta a otra). Un plano en espejo no se reconoce.
   - El asistente de plantas lo abre solo si los planos no cuadran.

   Carga el plano de arquitectura y colócalo (*Origen*, *Escala*, *Alinear*, *Mover*). *Activar* o doble clic =
   planta de trabajo (marcada ▶). El panel queda fijo a la izquierda, como en EasyDuct.

   **Cargar plano (DXF, DWG, PDF o IFC)**: el mismo botón y el asistente aceptan los cuatro formatos.
   - **DXF**: tal cual (capas, bloques, unidades del archivo).
   - **DWG** (GstarCAD, AutoCAD, Revit; versiones R14 a 2018 y posteriores): RedAire lo pasa a DXF con **su
     propio conversor** (hecho en Rust con la librería acadrust, sin instalar nada). La primera vez que cargas un
     DWG, el cuadro te ofrece **Descargar el conversor de RedAire** (unos 6 MB, una sola vez; se guarda fuera de
     la carpeta de RedAire y las actualizaciones no lo borran; si sale uno nuevo, RedAire lo trae solo). También vale el **ODA File Converter** (gratuito)
     que tengas instalado, el que tenga configurado FreeCAD (Preferencias → Importar/Exportar → DWG) o `dwg2dxf`
     de LibreDWG, o guardar el plano como DXF desde el CAD («Guardar como» → DXF). El plano convertido se guarda:
     cambiar de planta o contar plazas no lo vuelve a convertir.
   - **PDF**: solo PDF vectorial (trazado desde el CAD; uno escaneado no tiene líneas y se avisa). Te pregunta la
     **página** y la **escala** del plano (1:50, 1:100…, la del cajetín): el PDF no la guarda. Lee las capas del PDF
     si las trae (AutoCAD y GstarCAD las sacan); si no, agrupa por color, y los rellenos van aparte para poder
     apagarlos con *Capas*. No lee textos. Comprueba siempre la escala con *Escala* (dos puntos sobre una cota
     conocida).
   - **IFC** (arquitectura o estructura): te pregunta qué **planta del IFC** va en esta planta (propone la de igual
     nombre o cota) y la **altura de corte** sobre su suelo (1,00 m, como un plano de planta). Corta muros,
     pilares, puertas, ventanas y escaleras y dibuja las vigas en proyección, cada cosa en su capa. Si lo marcas,
     crea además las **vigas y pilares** de RedAire (avisos de descuelgue al trazar) y un **local** por cada
     espacio (IfcSpace), con su nombre y contorno: luego les pones tipo y datos en *Datos de los locales*. Volver
     a cargar el IFC los pone al día (no los duplica). Hace falta ifcopenshell (viene con FreeCAD 1.0+).
     **Origen y norte**: Revit, ArchiCAD y otros los guardan cada uno a su manera. El primer IFC se pone junto al origen y sin
     girar; los siguientes, encima, y te dice por qué dato han casado (coordenadas reales, las del archivo u origen de
     proyecto). Si la posición, las cotas o los pilares no cuadran, avisa: míralo con *Alinear solas las plantas…*.
2. **Traza el conducto** (R, T): eliges circuito (impulsión, retorno, extracción, admisión, expulsión).
   Cada circuito va a su red y con su color. *Sección* y cotas con 🔒: ancho, alto o Ø fijados (sin candado los
   calcula RedAire); se cambian luego en la línea (*RedAire · medida*).
3. **Equipo**: ventilador o UTA (R, Q), fancoil (R, K) o recuperador. Al colocar el ventilador o la UTA te
   pregunta qué equipo es (UTA, ventilador, extractor o el nombre que escribas), el **fabricante y la serie**
   (S&P, Casals… o «ninguno» y su curva en Propiedades), el montaje y sus pérdidas internas de ficha. Sin equipo,
   RedAire lo pone en el único extremo libre y lo avisa.
4. **Terminales**: con imán (R, G rejillas, R, H difusores) o repartidos en un conducto (R, R): pulsas el botón y
   **pinchas el conducto**; no hace falta seleccionarlo antes.
5. **Calcula** (R, D) o **Calcular e informe** (R, C): dimensiona, dibuja en 3D y abre el informe con
   los recorridos y el camino crítico primero.
6. **Revisa**: consulta con clic (R, S), avisos (R, W) y el estado del cálculo.
7. **Entrega**: planos PDF (R, M), etiquetas y DXF (R, E), despiece (R, F), BC3 (R, X), BIM (R, B), IFC (R, I).

**Planta de trabajo**: las herramientas que piden un clic en la planta (ventilador, rejilla natural, CO, cuadros,
zona de garaje, locales, vigas y pilares, CFD, recuperador) trabajan en la planta activa (▶ en *Plantas*). Si la
activa no es de este archivo y hay varias plantas, **te pregunta en cuál** y la deja activa; antes cogía la primera
sin decir nada.

**Cuadrícula**: 100 mm, línea gruesa cada metro (como EasyDuct). Mostrar/ocultar: G, R. Cambiarla:
Preferencias → Draft → Cuadrícula.

## Atajos (pulsa R y luego la letra)

| Barra | Comando | Atajo |
|---|---|---|
| Inicio | ? ¿Qué es esto? (ayuda de cualquier botón) | R, 1 |
| Inicio | Asistente Claude (chat sobre el proyecto) | R, 0 |
| Edificio | Plantas y planos (DXF, DWG, PDF, IFC) | R, P |
| Edificio | Organizador (plantas, sistemas, etiquetas, escenas) | R, Y |
| Edificio | Biblioteca propia (rejillas y ventiladores) | R, 5 |
| Trazado | Pasos: dibujar la red guiado | — |
| Trazado | Colocar ventilador / UTA | R, Q |
| Trazado | Dibujar conducto | R, T |
| Trazado | Sacar ramal (te) | — |
| Editar red | Crear red de conductos | R, N |
| Trazado | Colocar fancoil | R, K |
| Trazado | Colocar rejillas (imán) | R, G |
| Trazado | Colocar difusores | R, H |
| Editar red | Terminales en conducto | R, R |
| Trazado | Flexible a difusores | R, J |
| Editar red | Copiar o mover red | R, O |
| Editar red | Bloquear medida (ancho / alto) | R, 2 |
| Trazado | Eje de corte | R, L |
| Cálculo | Calcular red | R, D |
| Cálculo | Actualizar resultados (sin redimensionar) | R, A |
| Cálculo | Ver resultados | R, V |
| Cálculo | Ruido (vecinos y locales) | R, 6 |
| Climatización | Simular con el ventilador real | R, 7 |
| Climatización | Pérdidas térmicas del conducto | R, 8 |
| Zonas comunes | Local (basuras, trasteros, CT, CGBT…) | R, 9 |
| Cálculo | Consultar (clic en un elemento) | R, S |
| Cálculo | Mostrar/ocultar avisos | R, W |
| Documentos | Calcular e informe | R, C |
| Documentos | Etiquetas y plano DXF | R, E |
| Documentos | Texto en el plano | R, 3 |
| Documentos | Medir y acotar | R, 4 |
| Documentos | Planos con cajetín (PDF) | R, M |
| Documentos | Despiece de taller y materiales | R, F |
| Documentos | Exportar vista (DXF) | R, Z |
| Documentos | Mediciones BC3 (Presto) | R, X |
| BIM | Generar modelo BIM | R, B |
| BIM | Exportar IFC | R, I |
| Ayuda | Hoja de ayuda | R, U |

Sin atajo: recuperador, pérdida adicional o compuerta, conectar seleccionados, dimensionar de nuevo.

## Imán de terminales (R, G · R, H)

El terminal sigue al ratón y se pega a la cara más cercana del conducto; clic lo deja puesto, con
cuello y conectado.

- **Caras**: lateral izquierda/derecha, abajo, arriba y frontal (final libre). Bocas y difusores
  lineales: solo abajo o frontal.
- **Colores**: verde bien · ámbar se puede, pero en impulsión el recto desde la pieza anterior es
  menor que 1,5 × lado mayor · rojo no cabe o se solapa (hueco 100 mm).
- **Anclajes**: primer punto posible, primero con recto suficiente, centro del hueco y último punto.
  A menos de 150 mm se engancha; entre medias, pasos de 50 mm.
- **Cara opuesta**: pon una rejilla y acerca la siguiente a la cara de enfrente: anclaje
  «enfrentada con R-xx» (garajes, extracción a dos caras).
- **Alineación**: misma X o Y que otro terminal = anclaje «alineada con R-xx», con línea discontinua.
- **Flexible**: bocas y difusores lineales con plenum van con flexible; campo *Flexible a la boca*.

| Tecla | Hace |
|---|---|
| R | Gira el terminal |
| T | Cambia la cara interior (abajo/arriba) |
| Retroceso | Deshace el último |
| Esc o Aceptar | Termina y calcula |

## Organizador (R, Y)

Panel fijo como el Esquema de SketchUp, ordenado como el IFC:

- **Plantas**: planta → red → clase IFC → elementos. **Sistemas**: circuito → red (aunque cruce plantas).
- Casilla = ojo; clic selecciona (un tramo o una pieza) y centra; doble clic renombra; buscador.
- **Estilo**: tipo, circuito, velocidad (verde / ámbar / rojo) o estado del cálculo. **Rayos X**.
- **Etiquetas**: escribe (Fase 1, Existente…) y *Poner a la selección*; van al IFC.
- **Corte**: aísla la planta activa (o la elegida); la barra baja el corte superior.
- **Ficha**: clic en una red, tramo o terminal. **Informe de lo seleccionado**: CSV para Excel.
- **Escenas**: *Guardar vista actual* (cámara, planta, visibilidad, estilo); doble clic para volver;
  *Lámina* saca su plano con cajetín. R, M con escenas pregunta: por planta o por escena.

## Componentes (barra Edificio)

Selecciona (conductos, terminales, equipos) → *Componentes* → *Guardar la selección* con un nombre.
Para repetirlo: *Componentes* → *Insertar*, elige planta y haz clic en su punto base. Sirve en otros proyectos.

## Equilibrar redes (barra Cálculo)

Propone por ramal la **apertura** del terminal (curvas del catálogo) y una **compuerta de mariposa** (CR-…)
con el ángulo; *Aplicar* las pone, dibuja las compuertas y recalcula. Tolerancia 5 % del ΔP crítico.

## Interferencias (barra Cálculo)

Cruza conductos con otras redes, pilares y vigas del DXF (pon el *CantoVigas* en la planta), equipos y sólidos
de otros oficios. Cubos rojos en los choques y lista de **pasos de muro** con el hueco (medida + 50 mm/lado).

## openBIM

- Panel Plantas → *Plantas del IFC de arquitectura*: mismas plantas, cotas y GlobalId que el arquitecto.
- Con un plano IFC de arquitectura cargado, el IFC que exportas sale en **sus mismas coordenadas**: se abren uno sobre otro.
- El IFC conserva los **GlobalId** entre entregas; cada elemento lleva su rótulo en *Tag*.
- Interferencias → *Exportar BCF*: incidencias para BIMcollab, Solibri, Navisworks, Bonsai…
- Al exportar IFC se comprueba el IDS de RedAire (si está ifctester).

## Sectores de incendio

**Sectores de incendio** (barra Cálculo, también en garajes, con su paso opcional en Pasos; en zonas comunes, climatización y
viviendas, menú RedAire): propone sobre el plano de la planta los sectores, los locales de riesgo especial, las escaleras y los vestíbulos, con la EI de cada uno y por
qué (CTE DB-SI, SI 1, tablas 1.1, 1.2, 2.1 y 2.2). **Es una propuesta**: la sectorización es del proyecto y la valida el técnico.

1. Ten cargado el plano de la planta y, mejor, pasado por «Reconocer plano»: uso las capas de superficies, muros y puertas. Si
   el plano trae la planta dibujada varias veces, te pregunto cuál.
2. Arriba, los datos del edificio: uso principal, si la planta está bajo rasante (lo propongo por su cota), altura de evacuación,
   rociadores y altura libre. Con varias plantas, di también si los sectores siguen en las otras: un garaje unido por la rampa es uno.
3. En la tabla, di qué es cada zona (en amarillo, lo que tiene dudas), con cuál va, y marca *Confirmo* en lo que supongo por la forma.
4. Los cuartos que el DB-SI no clasifica (bombas de PCI, telecomunicaciones, extractores) los decides tú en *Compartimentación*:
   dentro del sector que los rodea, o aparte y con qué EI.
5. Abajo salen las puertas que dan a algo que el plano no deja reconocer (P1, P2…, en la vista): di si hay un vestíbulo de
   independencia, una escalera, el exterior u otro local.

Lo que no contestes se guarda en *Dudas*, en cada zona. Al volver a pulsar el botón se conserva lo que elegiste. Las paredes con
EI cuentan como muros de sector en «Sectorización: compuertas cortafuegos», van al DXF en la capa RA_SECTORES y al IFC como
IfcSpatialZone de tipo FIRESAFETY, juntas por sector en un IfcZone. Los forjados no salen de una planta: márcalos en
*ForjadoSectoriza*.

## Sectorización (barra Cálculo)

Capas de sector en el DXF (SECTOR, EI 90…) o forjados con *ForjadoSectoriza*: dibuja la compuerta cortafuegos
EI t (i↔o) en cada cruce (CTE DB-SI, SI 1-3). **Es KOOLAIR**: FDR-3G en conducto circular (DN 100-1000) y FDS-3G en
rectangular (100x100 a 1200x800), a la medida del conducto y con la ΔP de su ficha al caudal del tramo; avisa si pasa
de 12 m/s o si el Ø no es un DN del catálogo. Si usas otra compuerta, escribe su ΔP en «Perdida» y manda esa.

**En las redes de humos de garaje no hay compuertas** (cerrarían la extracción de humos): el tramo que cruza el sector
queda con **conducto EI** 60 o el del elemento si es mayor (CTE DB-SI SI 3-8 c y SI 1 3.2 b), foseado de placa rosa
por defecto. Cámbialo con «Conducto EI (foseado)».

Las tuberías de RedAgua que cruzan un sector también se miran (suelo radiante, bomba de calor, fancoils y sus desagües): no llevan
compuerta. Con 50 cm² de sección o menos, contando el aislamiento, la norma no pide nada; con más, dispositivo intumescente o
sellado ensayado, EI t (i↔o).

**Conducto EI (foseado)** (barras Trazado garaje y Editar red; paso opcional de Pasos): pincha el tramo (cada clic
añade otro) y elige el motivo y dónde va. **Interior**: foseado de placa de yeso resistente al fuego («placa rosa»);
escribe las capas y la clasificación del sistema ensayado de tu fabricante (RedAire no tiene esa ficha: PENDIENTE).
**Exterior**, vertical por fachada: conducto de doble pared **Jeremias SV-FT** (EI 60, 50 mm de aislamiento; o
EI 120-240, 100 mm), solo circular de Ø 130 a 800. Con el motivo «vertical por fachada cerca de huecos», «📍 Medir
hasta el hueco» y pincha la ventana: a menos de 1,50 m pide **EI 30** (Ayuntamiento de Madrid, consulta CU 58/13,
por analogía con los conductos de cocina del DB-SI SI 1 tabla 2.1). El recuadro dice qué EI pide la norma y si lo
elegido la cubre: **verde** bien, **ámbar** falta un dato o hay que confirmarlo con el fabricante (sentido i↔o, Ø
fuera de gama, conducto rectangular para Jeremias), **rojo** no llega a los minutos que pide la norma. Va al BC3
(ml, con su texto), al plano DXF (capa RA_PROTECCION_EI, marca EI-01…) y al IFC (FireRating del tramo).

## Empezar

En el selector de bancos de FreeCAD salen los dos bancos de **RedIFC**: **RedAire Conductos** y **RedAgua** (en
preparación). Al activar RedAire Conductos pregunta **¿Qué vas a hacer?**: primero el
uso (garaje, oficinas, gimnasio, colegio, viviendas, residencias) y, si ese uso tiene varios proyectos, cuál
(garaje: nuevo o as-built; viviendas: ventilación, climatización o zonas comunes). Se cargan sus normas, sus barras,
sus Pasos y la forma de hacer las redes. Otra vez: botón *Nuevo proyecto* (barra Inicio).

## Ambiente climatización (barra Edificio → Ambiente del proyecto)

**Climatización de oficinas, gimnasios, colegios, residencias o viviendas** (RITE): carga la categoría IDA del uso
(IT 1.1.4.2.2: oficinas, colegios y residencias IDA 2, 12,5 l/s·persona; gimnasios IDA 3, 8 l/s·persona) y la
ocupación de partida del DB-SI (SI 3, tabla 2.1) si el proyecto no la da; deja el circuito de trazado en impulsión y enseña
solo lo que sigue Pasos: **Trazado climatización** (ventilador / UTA, recuperador, fancoil, conducto, ramal,
montante, colocar y conectar, flexible a difusores), **Calcular climatización** (con «Simular con el ventilador real»,
R, 7, y «Pérdidas térmicas del conducto», R, 8) y **Documentos climatización**. Difusores y lo poco usado de «Editar
red» siguen en el menú RedAire. En climatización las redes nacen con **flexible a los difusores** puesto (el botón
lo quita o lo pone en una red). **Ventilación de viviendas** (HS 3): lo mismo sin fancoil, difusores, flexible ni
pérdidas térmicas. En un garaje estas barras no salen.

### Gimnasios

**Gimnasio** (inicio → Gimnasio): climatización y ventilación con las salas de un gimnasio. Al dibujar cada sala con
«Local climatizado» eliges su tipo: cardio, funcional, boxeo, musculación, clases, yoga, recepción, vestuario, aseo o
almacén. El aire exterior es el mayor de dos: 8 l/s por persona (RITE, IDA 3) y el que diluye el CO2 de la actividad a
800 ppm (RITE IT 1.1.4.2.3, que lo admite para locales de deporte). Vestuarios y aseos, 2 l/s·m² de extracción (IT
1.1.4.2.5). La actividad y las personas estimadas de cada sala son HIPÓTESIS: escribe las personas del proyecto.

**Locales del plano** (barra Gimnasio): lee el plano de la planta (DXF, DWG o PDF) y propone todas las salas de una vez, con
su número en la vista. Donde una sala está abierta a otra, la cierra con una línea (pasos de hasta 10 m, criterio RedAire).
Escribe el nombre de las que quieras crear; las que dejes sin nombre no se crean. Lee también las ventanas de cada pared y las
vigas o cerchas de su capa. Una planta 2D no dice las alturas: escribe la altura libre y la altura bajo vigas. Si alguna sala
no sale o sale unida a otra, dibújala con «Local climatizado».

**Trazar local** (barra Gimnasio): di por qué pared va la impulsión, por cuál el retorno, la máquina y la altura del eje, y
RedAire dibuja los conductos por el perímetro, pone las rejillas hacia dentro, reparte y calcula. El clima va del centro a las
paredes. Al terminar lista lo que ha supuesto y lo que hay que mirar. Para corregir, repítelo: sustituye lo que trazó antes en
ese local y no toca lo dibujado a mano. Avisa si el conducto toca una viga o cercha del modelo, pero no la esquiva. Por ahora
lleva una máquina por local y no dibuja la toma, la expulsión ni el retorno del clima. Con el asistente Claude se dice con
palabras («impulsión por la pared de Musculación») y guarda una imagen del local.

**Datos del gimnasio** (barra Gimnasio): todas las salas en un cuadro, con tipo, personas a la vez, caudal por carga
térmica y aire que pasa entre salas (+ entra, - sale). Debajo, el municipio y la distancia de cada expulsión a las ventanas.
Al aceptar reparte: el aire exterior a las rejillas de ventilación, la carga a los difusores de clima, y el retorno saca
lo que entra. Una red es de clima si sale de un fancoil; si sale de una unidad de conductos puesta como ventilador, elige
«clima» en su propiedad **ServicioGimnasio**.

**Comprobar gimnasio** (barra Gimnasio): informe por sala con el aire exterior, el equilibrio entre lo que entra y lo que
sale, y las reglas de trazado: ventilación pegada a la pared (60 cm), rejillas hacia dentro, impulsión y retorno en paredes
distintas o a 3 m, clima centrado y rejillas a 1,5 m de los difusores. Y del conjunto: cruces entre conductos, versión de
bocas del recuperador que menos cruza, codos que girarían la sección (no se pueden fabricar) y salidas a la calle. Las
reglas de trazado dan REVISAR y decides tú; las distancias se cambian en la configuración (gimnasio). De las ordenanzas de
salida de aire solo está Torrejón de Ardoz; en otro municipio sale PENDIENTE.

**Versión de bocas** (S&P CADB/T-HE-D PRO-REG): LH o RH, según a qué lado del cuadro eléctrico quedan la impulsión y la
extracción del local. Se elige al colocar el recuperador o en su propiedad **VersionBocas**, y así se pide.

**Registros junto a rejillas**: en gimnasios no se ponen a menos de 2,5 m de una rejilla sin compuerta por medio, porque se
quita la rejilla y se inspecciona por ahí. En otra red, con la propiedad **RegistroLejosRejilla** (0 = no se aplica).

**Fancoil y su embocadura**: el fancoil de catálogo (Daikin FWD) se dibuja con su ancho, fondo y alto detrás de
la boca de impulsión, y de la boca al primer tramo va la **embocadura a máquina**: reducción a dos caras (manual
de montaje CLIMAVER 2.5.2) con cada cara a 15° como máximo (3.1). Su ΔP se suma a la que pide el fancoil, se mide
(UNE 92315 en CLIMAVER; UNE 100716 en chapa) y en CLIMAVER el BC3 lleva el perfil PERFIVER H del perímetro de la
boca. Escribe la boca del plano del fabricante en la propiedad **BocaImpulsion** («ancho x alto»); si no, se toma
la cara del aparato y sale marcada como HIPÓTESIS. Si tras la embocadura hay menos tramo recto que 1,5 veces el
lado mayor de la boca, avisa (recomendación del manual 3.1). La **te al final del principal** en CLIMAVER sale con
un zapato a cada lado y el principal acaba en tapa.

**Local climatizado** (barra Trazado climatización; paso de Pasos tras las plantas): pincha las esquinas del local
(o I y un clic dentro, y el contorno sale del plano) o selecciona su polilínea cerrada. Al cerrarlo eliges la zona
de ocupación (CTE DB-SI, SI 3, tabla 2.1) y, si las tienes, las **personas** y el **caudal por carga térmica**.
Sale la ocupación (superficie / m² por persona, redondeada hacia arriba; es la de evacuación, la máxima: si el
proyecto fija otra, escríbela), el **aire exterior** del RITE (IDA del uso × personas, IT 1.1.4.2.3 método A) y el
**caudal del local**: el mayor de los dos. En viviendas solo cuenta el de carga (el aire interior lo cumple el HS 3).

**Caudal por local** (barra Trazado climatización; paso de Pasos tras los difusores): pone en cada difusor de
impulsión que cae dentro de un local el caudal del local a partes iguales (redondeado a 10 m³/h hacia arriba) y
recalcula. Se hace solo al cerrar un local; púlsalo si mueves o añades difusores. Avisa de los locales sin difusores
y de los difusores fuera de todo local, que se quedan con su caudal.

## Ambiente zonas comunes (barra Edificio → Ambiente del proyecto)

*Ventilación de zonas comunes* de edificios de viviendas: cuarto de basuras, trasteros, centro de
transformación, CGBT, contadores, RITI, sala de bombas PCI y grupo electrógeno. Se aprovechan
las plantas y sus DXF del mismo proyecto (no se borra nada). El panel **Pasos** acompaña de principio a fin:
plantas → locales → datos → extractor → conducto → rejillas → aporte → repartir → compuertas → informe.
En este ambiente las barras llevan solo lo que pide Pasos (unos 33 botones: Perfil, Edificio, Trazado zonas
comunes, Zonas comunes, Calcular zonas comunes, Documentos zonas comunes y BIM). Lo poco usado (montante entre
plantas, editar red, equilibrado, interferencias, taller, texto y cotas…) sigue en el menú RedAire. Garaje,
climatización y CFD no salen.

**Local** (R, 9, barra Zonas comunes): pincha las esquinas del cuarto sobre el DXF por la **cara interior de los
muros** (se enganchan a las esquinas del dibujo; Enter o la primera esquina cierra), o selecciona antes su
polilínea cerrada. Mientras dibujas, el recuadro amarillo da los **m²** y el caudal orientativo (basuras 10 l/s·m²,
trasteros 0,7 l/s·m²) y avisa si el contorno se cruza. Al cerrarlo se abre «Datos de los locales». El área es la
del contorno; si la superficie útil del proyecto es otra, escríbela en «Sup. útil» y manda esa.

**Datos de los locales**: un cuadro con todos los locales: tipo, superficie útil, altura, ventilación natural,
kVA y número de trafos (aceite o seco), calor de los cuadros o del motor, y en el grupo electrógeno el aire del radiador y el de combustión de su
ficha (con radiador remoto, el calor irradiado). A la derecha, al momento: caudal exigido, admisión (4·q cm², tabla 4.1), riesgo especial del DB-SI
(tabla 2.1: EI 90/120/180) y el criterio CTE. Basuras y trasteros: HS 3 tabla 2.2, 3.1.2 y 3.1.3; el resto:
HS 3 1.1 remite al RITE y a su reglamento (trafo: pérdidas del Reglamento UE 548/2014, Q = P/(ρ·cp·ΔT) o
rejillas naturales; bombas PCI: UNE 23500).
En el CT, **Compañía** (i-DE, UFD o e-distribución) añade el criterio de su proyecto tipo (i-DE MT 2.11.03, 6.1.4:
ventilación natural, Cr 0,4, ΔT 15 °C, H entre ejes de rejillas) y avisa si esa compañía la exige natural; en
**Pérdidas CT (kW)** escribe las pérdidas de la placa del trafo más las del cuadro de BT y RedAire usa esas en vez
de las del Reglamento 548/2014.

**Trasteros, basuras y escaleras** (guía de ventilación del Ayto. de Madrid, 2026): en «Datos de los locales»
los trasteros dicen si se ventilan **a través de la zona común** o independientes y la **separación vertical** de las
dos aberturas de paso de cada trastero (≥ 1,5 m, HS 3 3.1.3). En natural, cambia la *Posición* de las rejillas a
**mixta** si lo son: Comprobar mira que haya al menos dos y que ningún punto esté a más de **15 m** de una (en línea
recta sobre el contorno); con admisión abajo y extracción arriba, que estén separadas 1,5 m entre bordes. En
trasteros con extracción mecánica, ningún punto de la zona común a más de 15 m de una abertura. **Escalera
protegida** y **vestíbulo de independencia** (tipos de local, DB-SI anejo A): eliges la protección frente al humo.
*Ventanas*: ≥ 1 m² útiles por planta. *Conductos*: entrada y salida de 50 cm² por m³ de la planta (escalera +
vestíbulo; el volumen es área × altura o el que escribas), lados ≤ 4:1, y con «Rejillas en el muro» la de entrada
abajo (su parte alta a < 1 m) y la de salida arriba (su parte baja a > 1,80 m), cada una con la sección del
conducto. *Presión diferencial*: UNE-EN 12101-6, fuera de RedAire (queda PENDIENTE).

**Extractor del local** (botón «Colocar ventilador / UTA» en zonas comunes): te pregunta a qué local da servicio
(solo los de extracción mecánica; primero los que aún no tienen) y te propone la serie con su caudal exigido: S&P
TD-SILENT o TD EVO ECOWATT en cuartos y trasteros, CVAB ECOWATT si no llegan, IRB en el CT y CHAT en el grupo
electrógeno, con un modelo que da ese caudal a 150 Pa supuestos (criterio RedAire; con la red dibujada RedAire
elige el modelo que cumple). Clic donde va: se llama «EX-» y el nombre del local, y lo que dibujes desde él es
extracción. Los locales se nombran solos por su tipo y planta (Basuras Sótano 1, CT Sótano 1…) mientras no les
cambies el nombre a mano.

**Sala de reuniones y gimnasio**: aire exterior por ocupación (RITE IT 1.1.4.2, tabla 1.4.2.1): reuniones IDA 2,
12,5 l/s·persona; gimnasio IDA 3, 8 l/s·persona. Escribe las «Personas» del proyecto; si no, RedAire usa la
ocupación del DB-SI (SI 3 tabla 2.1: 1 m²/persona en salón de uso múltiple, 5 m²/persona en gimnasio con aparatos)
y te avisa (sale ESTIMADA en rojo: suele dar mucho más caudal que las sillas reales). En sus datos eliges cómo va:
con «Recuperador» marcado, recuperador de calor; sin marcar (lo que trae un local nuevo), **impulsor y extractor**:
«Ventilador» te pregunta el local y si colocas el extractor o el impulsor (lo que dibujes desde el impulsor es
impulsión), y el paso «Recuperador o impulsor» de Pasos coloca el impulsor que falta. «Colocar y conectar» propone la rejilla KOOLAIR 20-DH en la
impulsión y la 22-5 en la extracción. La comprobación pide la misma
impulsión que extracción y no pide rejillas de aporte en el muro. Sin recuperador y con más de 1008 m³/h, la
comprobación da NO CUMPLE (RITE IT 1.2.4.5.2). Con recuperador (botón «Recuperador de calor» en la barra de trazado): obligatorio si
expulsa más de 0,28 m³/s, 1008 m³/h (RITE consolidado, IT 1.2.4.5.2.1), y la unidad cumple el diseño ecológico
(IT 1.2.4.5.2.2: Reglamento UE 1253/2014, eficiencia térmica ≥ 73 %). La tabla 2.4.5.1 ya solo es exigible en
piscinas climatizadas (IT 1.2.4.5.2.3); RedAire la da como referencia. La comprobación mira la impulsión y la extracción dentro del local. El botón
«Recuperador de calor» te pregunta a qué local da servicio, la serie del catálogo y hacia dónde miran sus bocas, y
pide el clic donde va; deja un arranque en cada boca
y no se engancha a la red de otro extractor (la del basuras es exclusiva). Sus redes salen «PENDIENTE» hasta que
pongas sus rejillas.

**Compuerta cortafuegos (imán)** (barras de cálculo, Editar red y Trazado garaje; paso opcional de Pasos): acerca
la compuerta a un conducto y se pega a su eje. Si ese conducto pasa cerca (1,5 m, criterio RedAire) por un muro de
sector (capa SECTOR, EI 90…), la pared de un local de riesgo especial o un forjado sectorizador, salta a ese paso y
toma su EI. El recuadro te dice qué hacer según el color: **verde**, clic y queda puesta; **ámbar**, falta la EI
(elígela arriba en «Resistencia»); **rojo**, aquí no (sección ≤ 50 cm², DB-SI SI 1 3.2, o ya hay otra a menos de
300 mm). Mientras la mueves ves el tramo, su medida y caudal, la compuerta KOOLAIR FDR-3G (circular) o FDS-3G
(rectangular) que va, su ΔP de catálogo y la velocidad. Queda como CF-nn con su «ResistenciaFuego»; Retroceso
deshace la última y Esc termina y calcula. «Pérdida adicional / compuerta» con tipo «compuerta cortafuegos» abre
esta misma herramienta.

**Grupo de presión de agua fría y sala técnica de ACS**: el CTE DB-HS 4 no fija la ventilación del cuarto del
grupo de presión; RedAire la calcula con el calor de los motores (de la ficha o, sin él, el 10 % de los «kW bombas»)
a ΔT 10 K, con un mínimo de 2 ren/h (criterio RedAire). En la sala de ACS (alimentada con agua: intercambiadores,
acumuladores y bombas) pon la potencia térmica: si pasa de 70 kW es sala de máquinas (RITE IT 1.3.4.1.2.1) y riesgo
especial bajo; el caudal sale del calor que disipan sus equipos, con un mínimo de 2 ren/h y, en sala de máquinas,
no menos de 1,8·PN + 10·A m³/h (IT 1.3.4.1.2.7); en natural directa, 5 cm²/kW repartidos en dos aberturas, a
50 cm o más de huecos practicables y rejillas de otros locales.

**Vertical hasta cubierta** (barra Trazado zonas comunes): te pregunta el **origen** (el local o, si no lo has
dibujado, la planta) y el **destino**: la cubierta con su plano, o una planta de encima (llega a su conducto, como
un montante). La cubierta es una planta más: «Plantas» → «Añadir planta» → «Cubierta del edificio», con su cota real
(cara superior del forjado de cubierta) y su DXF. Sin plano de cubierta solo se ofrece la cota ESTIMADA (suelo de la
más alta + su altura libre + 300 mm) y el recuadro sale en rojo avisándolo. Clic 1 en el patinillo junto al
conducto: se engancha a él. Si el extractor del local ya está abajo, la vertical es su **descarga**: en la boca se
pone la «boca de expulsión» (salida exterior), que lleva todo el caudal del local y suma a la presión del
extractor la de la vertical y la salida libre (ζ = 1 sobre la presión dinámica, ASHRAE; con sombrerete, la ΔP de su
ficha). Si no, coloca después el extractor en cubierta, en la boca. Clic 2 en el plano de cubierta, donde va la boca: si es el mismo sitio sube recta; si
no, sale 0,5 m por encima de la cubierta y corre hasta la boca. La boca queda a 1 m sobre la cubierta (2 m si es
transitable) por defecto; el cuadro pregunta si la ventilación es **híbrida** y, entonces, el **obstáculo** de la
cubierta a menos de 10 m (altura y distancia): la boca debe superar 1 m (2 m transitable), la altura de los obstáculos
a más de 2 m y 1,3 veces la de los que estén a 2 m o menos (HS 3, 3.2.1.5), y el recuadro dice si cumple. Con
ventilación **mecánica** el HS 3 no fija la altura: RedAire deja 1 m (criterio propio) o la que pongas. Va con un círculo de 3 m en el plano (capa RA_EXPULSION) para ver ventanas, puertas y
terrazas, y avisa de tomas de RedAire a menos de 3 m (HS 3, 3.2.1.4). Cada forjado es un paso de
compartimentación: patinillo EI, conducto EI t (i↔o) o compuerta en cada uno (HS 3, 3.2.3.5 → DB-SI SI 1, 3). Sale
en Pasos, en el informe de los locales y en el BC3 como un tramo más.

**Rejillas de ventilación del local (V60, 210-TA, 25-H)**: primero eliges la rejilla: **V60** intumescente
(EI 120) para la pared del local de riesgo especial con la zona común; **210-TA** (toma de aire exterior) o **25-H**
(rejilla exterior de lamas a 45°, opción **-MI con malla antiinsectos**) para el muro de fachada; estas dos no son
intumescentes y el informe lo recuerda en un local de riesgo especial. La 25-H cuenta con el área efectiva de su
tabla (Q/Vk). La **25-H-MI** (con malla antiinsectos) usa los mismos datos con la ΔP × 1,17 y el área efectiva un
7,5 % menor: la ficha de KOOLAIR no da el efecto de la malla y RedAire toma el aumento medio de resistencia de una
malla antiinsectos en persianas medido por Greenheck («Effects of Screens on Louver Performance»; VERIFICAR). Después, clic en el muro del local (el muro es el lado del contorno más cercano;
RedAire busca en el DXF su cara exterior, una línea paralela a menos de 40 cm, y centra la rejilla en el espesor; si
no la encuentra, lo dice y la deja en la cara interior). Pone una rejilla intumescente **KOOLAIR V60** (EI 120) ya
con su medida: sin extractor, a 30 cm del suelo y a 30 cm del techo (ventilación natural); si el local ya tiene
rejillas de extracción, solo la de admisión abajo. La medida sale de los cm² exigidos en cada hueco: 4·q (HS 3 tabla 4.1; basuras y trasteros con admisión
abajo y extracción arriba separadas 1,5 m, 3.1.2 y 3.1.3) o, en el centro de transformación, Sr = P/(0,24·K·√(h·ΔT³))
en cada rejilla. Área libre de la V60: 60 % de la nominal (catálogo KOOLAIR serie V), de 100 a 600 mm en pasos de 50;
si no cabe en una, varias a 200 mm entre ellas. Si la pared pide EI 180, la V60 no vale y el informe lo dice.

**Repartir caudal de los locales**: el caudal exigido de cada local en las rejillas de extracción que hay dentro
(una medida para todas) y en sus rejillas de admisión natural; calcula solo. No hace falta pulsarlo: el informe lo
hace antes, por eso ya no está en la barra.

**Informe y comprobación CTE de los locales**: reparte el caudal, calcula y abre el informe HTML para la memoria con un resumen por local (planta,
tipo, superficie, criterio y apartado, caudal exigido y de proyecto, extractor, rejillas, aporte, riesgo especial
y estado) y el detalle: extracción, admisión, conducto exclusivo de basuras (HS 3 3.1.2), compuerta EI t (i↔o) en
cada paso por las paredes de un local de riesgo especial (DB-SI SI 1, 3) y la nota del DB-HR sobre el ruido del
extractor. Los locales de riesgo especial cuentan como sector en «Compuertas cortafuegos».

## Ambiente ventilación de viviendas (barra Edificio → Ambiente del proyecto)

*Ventilación de viviendas (VMC)*, CTE DB-HS 3 (versión de 2019), **individual por vivienda**: el aire entra por
aireadores en los locales secos (dormitorios, salón-comedor), pasa por las puertas y sale por bocas de extracción
autorregulables en los húmedos (cocina, baño, aseo, lavadero) hacia el extractor de la vivienda. El panel **Pasos**
acompaña: plantas → locales de cada vivienda → datos → extractor → conducto → bocas → expulsión a cubierta →
repartir → comprobar HS 3. Circuito de trazado: extracción, conducto circular (bocas Ø125).

**Locales desde el plano** (barra Viviendas): pincha dos esquinas que abarquen una vivienda. RedAire lee sus
rótulos (DORMITORIO, HAB., SALÓN, ESTAR-COMEDOR, COCINA, BAÑO, ASEO, LAVADERO, PASILLO…) y la superficie escrita al
lado (S = 12,35 m²), saca el contorno de cada local de los muros y puertas (la puerta abierta se cierra por su hoja)
y propone una tabla con el tipo, el área y avisos (si el área no cuadra con la escrita, si el contorno no se cierra
o si es una terraza). Cambias tipos, quitas los que no sean y aceptas: se crean los locales de la vivienda y se
cuentan sus dormitorios. Lo que no salga, con **Local de vivienda**.

**Local de vivienda** (barra Viviendas): primero te pregunta de qué vivienda es el local (o creas una nueva con su
nombre y sus dormitorios); luego pinchas dentro del local (**Pinchar dentro** o la tecla I: el contorno sale del
plano), pinchas las esquinas sobre el DXF (Enter o la primera esquina cierra) o
seleccionas antes su polilínea cerrada. Al cerrar eliges el tipo: dormitorio principal, dormitorio, salón-comedor
(estudio y parecidos cuentan como estar), cocina, cocina-comedor (zona seca y húmeda, cada una con su caudal),
baño, aseo, lavadero o pasillo. En la barra de estado sale su caudal y el de toda la vivienda, y lo que le falta.

**Datos de las viviendas**: arriba, por vivienda: dormitorios (fila de la tabla 2.1; -1 = los dormitorios
dibujados), bocas autorregulables **Siber BE** o **S&P ALIZE BAR**, aireadores **Siber EA M**, **EA ISO** (acústico
30 dB) o **EA ISO C** (35 dB) y dónde va el conducto de extracción (junto a un local habitable, en cubierta, o en patinillo que cumple el
DB-HR / cuarto de instalaciones). Abajo, por local: el tipo
y, al momento, el caudal, las aberturas y el modelo. Caudales (tabla 2.1, l/s): dormitorio principal 8, resto 4;
estar 6 / 8 / 10 con 0-1 / 2 / 3 o más dormitorios; húmedos, mínimo total 12 / 24 / 33 y por local 6 / 7 / 8.
**Equilibrio** (DB-HS con comentarios, comentario a la tabla 4.1): el caudal de la vivienda es único, el mayor de la
suma de los secos y del mínimo de húmedos; los menores suben en proporción a los de la tabla 2.1, nunca por debajo.
Aberturas (tabla 4.1): admisión y extracción 4·q cm², paso el mayor de 70 cm² y 8·q (vale un aireador o la
holgura bajo la puerta, 3.2.1.2). **Módulos**, como la justificación CTE de Siber: cada boca, la más pequeña ≥ la
extracción del húmedo; cada aireador (caudal a 20 Pa, hasta 4 iguales), el más pequeño ≥ el caudal de la tabla 2.1
del seco; si los aireadores suman menos que las bocas, sube el del seco que más se queda corto hasta igualar
(p. ej. 4 dormitorios y 3 baños: aireadores 30 + 3 × 15 + 45 = 120 m³/h y bocas 4 × 30 = 120 m³/h).
La cocina lleva además la extracción de la zona de cocción, 50 l/s con conducto propio (HS 3 2.1.1 y 3.1.1).

**Condiciones de obra** (en «Datos de las viviendas», las de la guía de comprobación): por local, la **altura del
aireador** sobre el suelo (mayor que 1800 mm, HS 3 3.1.1-1 e), la **superficie practicable** de ventanas y puertas
exteriores (al menos 1/20 de la útil, 4.4; obligatoria en cocinas, comedores, dormitorios y salas, 3.1.1-2; en
baños y aseos solo se comprueba si se indica ventana) y si el húmedo está **compartimentado** (la boca, en el
compartimento del inodoro o de la zona de cocción, 3.1.1-1 f). Por vivienda, el **conducto de la campana**: propio, o
compartido con otras cocinas con válvula automática o antirrevoco en cada extractor (3.1.1-3). Lo que no indiques
(-1 o «Sin indicar») sale PENDIENTE: RedAire no lo supone.

**Sistema de cada vivienda** (multifabricante, en «Datos de las viviendas»): **autorregulable** (tabla 2.1, bocas
Siber BE o S&P ALIZE BAR y aireadores Siber EA) o **higrorregulable** de un fabricante con su DIT: **Aldes** (DIT
556R/18, tabla V y VI; bocas Cn/Bn BAHIA y entradas EH) o **Siber** (DIT 597R/23; bocas BH y entradas EA ISO HY).
En la higro eliges además la **zona climática** (A a E): las bocas de cocina y baño y las entradas por local salen de
la tabla del DIT según habitaciones (dormitorios), baños y zona, y la red se dimensiona con el **caudal máximo** de
cada boca (presión de trabajo 80-160 Pa). Si el DIT no recoge esa vivienda (p. ej. 3 habitaciones y 1 baño), sale
PENDIENTE. El DIT de Aldes tenía validez hasta octubre de 2023: compruébalo con el fabricante.

**Repartir caudal de las viviendas**: pone en las bocas de extracción dibujadas dentro de cada local húmedo el
caudal de su módulo (repartido si hay varias) y calcula. Avisa de los húmedos sin boca.

**Comprobar HS 3 de las viviendas**: reparte, calcula y abre el informe por vivienda: caudales de la tabla 2.1,
equilibrio, aberturas con su modelo, extracción dibujada frente a la exigida, aireadores frente a bocas, sección de
cada tramo frente a la 4.2.2 (S ≥ 2,5·q cm² junto a un local habitable, 1,5·q en cubierta; en patinillo que cumple el
DB-HR o cuarto de instalaciones no fija mínimo) y la cocina de 50 l/s. CUMPLE / NO CUMPLE / PENDIENTE con su fuente.

La **Vertical hasta cubierta** también sale de un local húmedo de la vivienda: boca de expulsión a 3 m de tomas,
ventanas y terrazas (HS 3, 3.2.1). Montante entre plantas, equilibrar, interferencias y simular siguen en el menú
RedAire.

## Ambiente garaje (barra Edificio → Ambiente del proyecto)

**Modo guiado**: al elegir el garaje se abre el panel **Pasos** con el flujo completo (datos del garaje →
extractor → conducto → ramales → rejillas → admisión → silenciador → accesorios → CO → cuadro DEMARO →
cuadro de bomberos → repartir → comprobar CTE → informe → BC3) y el cuadro **Datos del garaje** (todas las
plantas en una tabla). Al colocar un extractor o impulsor se pregunta catálogo, clase de humos y montaje.

Aplica *Ventilación de garajes*: aparecen las barras **«Trazado garaje»** (extractor, impulsor, conductos,
rejillas y **rejillas de admisión natural**) y **«RedAire · Garaje»**; se ocultan «Trazado» (Ventilador/UTA) y
«Climatización». Pon en cada planta plazas, superficie útil y altura libre (grupo «Garaje» en Propiedades; las plantas
nuevas ya lo traen), dibuja las redes de extracción con sus rejillas y usa los botones de la barra Garaje:
*Repartir caudal* y *Comprobar CTE* (HS 3 3.1.4.2 y SI 3-8).
*CriterioCaudal* de la planta: auto (SI con control de humo), máximo, CTE DB-HS, CTE DB-SI, OCAS (7 ren/h) o REBT
(15 m³/h·m²). Detectores de CO: barra Garaje (1 cada 200 m², a 1,5-2 m; *OrdenanzaMadrid*: 50 ppm). Admisión natural: área ≥ 4·q cm² (HS 3 tabla 4.1); *AdmisionNatural* de la planta: q = aportación (120 l/s·plaza, por defecto) o extracción (150 con control de humo).

**Silenciador circular** (botón SIL en «Trazado garaje» y en «Editar red»): pincha la ruta junto al extractor o
impulsor y elige S&P SIL-CZ o SIL-CZO. En Propiedades: *SilDiametro* (auto = el menor hasta 10 m/s de la ficha y
no menor que el conducto, o fijo) y *SilLongitud* (1, 1,5 o 2·D). Su ΔP sale de la ficha S&P al caudal del tramo
y a su longitud (SIL-CZO, Ø 400-1600; el SIL-CZ toma la del SIL-CZO, avisado, porque el catálogo no la da),
entra en el cálculo del ventilador y va al BC3 (RA5, ud, sin precio) con su atenuación por bandas.

**Accesorios del ventilador** (botón en «Trazado garaje» y «Editar red»): selecciona el extractor o impulsor de
catálogo (S&P CHGT, CVHT o TD-SILENT) y marca sus accesorios: acoplamientos elásticos F400, antirretorno,
antivibratorios, tapa… y qué lleva la boca libre (conducto, **persiana de sobrepresión PER-CR**, visera o rejilla).
Se dibujan y van al BC3. La ΔP de la persiana PER-CR (curva del catálogo según la velocidad en la boca) se suma a la
presión del ventilador; la del resto no la da el catálogo (aviso).

**Sala de ventiladores / piezas especiales a mano**: extractor en el suelo con *AlturaInstalacion* 0 en la
planta (o su Z en *Placement*); desde su boca, *Dibujar conducto* y **U** para el montante. Botón **Pieza
especial**: pincha el codo o el cambio de sección y elige codo de radio (R/D o R/W), de gajos, a inglete,
transición (θ) o K del catálogo; su K sustituye a la automática en el cálculo.

**Reconocer plano** (barras Garaje y Viviendas): lee el plano de la planta activa (DXF, DWG o PDF, también sus
textos y bloques) y propone qué es cada capa: muros, pilares, puertas, ventanas, rótulos de locales, contornos de
superficie útil, plazas, coches, mobiliario o cotas, con el porqué (el nombre de la capa en español o inglés, como
A-WALL o PLAZAS, o lo que contiene: rótulos, rayas de plaza, bloques de coche, arcos de puerta). Cada estudio nombra
sus capas a su manera: corriges lo que no sea y aceptas. Se guarda en la planta (y en las que usan el mismo plano)
y se recuerda para el siguiente plano con las mismas capas.

**Contar plazas** (barra Garaje): busca las plazas en el plano de la planta activa, dentro de su zona de garaje si
ya está marcada (márcala antes si el DXF tiene varias vistas o leyendas): bloques llamados plaza o coche, recintos
con tamaño de plaza (aunque cada lado sea una línea suelta o esté cortado por el número) y huecos entre rayas
paralelas. Marca cada plaza en verde en la vista (las de moto en azul) y dice cuántas salen por cada vía; una plaza
vista por dos vías cuenta una vez. Corriges el número si falta o sobra alguna y, al aceptar, pasa a las plazas de
la planta.

**Zona de garaje** (barra Garaje, Pasos): con la planta activa, pulsa **Pinchar dentro** (o la tecla I) y haz un
clic dentro del garaje: el contorno sale de los muros, pilares, puertas y ventanas del plano, se dibuja en naranja y
ves su área. Si dentro quedan núcleos de escalera, ascensores o pilares, te pregunta si se descuentan de la
superficie útil. También puedes pinchar las esquinas sobre el DXF (Retroceso deshace, Enter o clic en la primera
termina) o seleccionar antes una polilínea cerrada. Su área pasa a la superficie útil de la planta (suma de sus
zonas) y su contorno recorta las zonas de extracción.

**Suelo en pendiente** (barra Garaje, Pasos): si una parte del suelo no está a la cota de la planta (rampa, zona inclinada), pincha las esquinas de esa zona (Enter o clic en la primera termina), luego el punto más bajo y su altura sobre la cota de la planta en m, y por último el punto más alto y la suya. Al calcular, RedAire mira el suelo bajo cada tramo cada 25 cm y AVISA en el tramo bajo el que no quede la altura libre de paso de la planta (CTE DB-SUA 2: 2,20 m; Madrid 2,10 m puntual bajo conductos), con la zona y su pendiente. Solo avisa: no cambia el conducto; tú decides si lo subes, lo aplanas o lo desvías.

**Separación entre rejillas de extracción**: al colocarlas (imán o colocar y conectar) el recuadro amarillo dice
la distancia a la más cercana de la planta (< 10 m, HS 3 3.1.4.2-3 b; la UNE 100166 dice lo mismo). Botón
**Zonas de extracción (Voronoi)** (barra Garaje): dibuja la zona más cercana a cada rejilla; verde si ≤ 100 m²
(HS 3 3.1.4.2-3 a), rojo si no; el punto más lejano de cada zona sale como dato, sin juzgarlo (ninguna norma lo limita). Contorno: la zona de garaje (o, sin ella, el rectángulo de la plantilla DXF).

**Montaje del ventilador** (*Montaje* en Propiedades): colgado del techo (por defecto: kit de suspensión con
varillas y amortiguadores de muelle en el BC3; con ventilador de humos, anclajes metálicos), apoyado en el suelo
(bancada con antivibratorios) o en pared/cubierta.

**Detección de CO / NO₂** (barra Garaje): un cuadro dice qué pide el *Municipio* de la planta (Datos del garaje):
Madrid (OCAS art. 18-19) y Alcobendas, detectores de **CO + NO₂** (NO₂ y cobertura de 10 m por la UNE 100166
4.23); otro, solo CO (HS 3). Elige: **Repartir detectores en la zona de garaje** (malla de 14,1 m: cumple 1 cada
200 m² y ningún punto a más de 10 m), detectores a clic, la **central** o los **paneles de alarma** «Atmósfera
peligrosa — No acceder» (entradas, cada 50 m, ≥ 1 por planta). Comprobar CTE revisa número, altura, NO₂,
cobertura, central y paneles; el BC3 lleva cada aparato y el **cableado de bus** por planta (ml: árbol mínimo por
techo + bajadas + 10 %, criterio RedAire). La **cobertura** se ve con Voronoi: verde cubierto, rojo con huecos (> 11 m).
**Barrido del aire (CFD)** (barra Garaje, paso opcional), todo **sin salir de RedAire**, en un cuadro de 4 pasos
con recuadro amarillo: 1) OpenFOAM: si no está, «Instalar OpenFOAM» lo descarga (OpenFOAM v2212 de ESI para
Windows, unos 400 MB, con barra de avance) y abre su instalador (opciones por defecto, sin administrador); RedAire
lo detecta solo al terminar. No hace falta CfdOF (si lo tienes con OpenFOAM, también vale). 2) Caso: RedAire monta
solo el de la planta activa: la zona de
garaje con su altura libre, vigas y pilares, cada rejilla con su caudal por su **área efectiva** y mirando hacia
donde mira (el chorro sale a la vk de la ficha: su **alcance** sale del cálculo) y la admisión natural. Lo calcula
en segundo plano (simpleFoam); antes avisa si el alcance de una rejilla de impulsión choca con el muro o no llega a
la mitad del recorrido. 3) Cálculo: barra de avance con la fase (malla, cálculo), la iteración y los residuos, y
botón para cancelar; puedes cerrar el cuadro y seguir trabajando, RedAire avisa al terminar. 4) Resultado en la
vista de FreeCAD, en el grupo «CFD <planta>» y con casillas para encender y apagar cada capa: velocidad a 1,7 m
(rojo aire casi quieto < 0,10 m/s, ámbar lento, verde barrido), flechas, dos cortes verticales por el centro y
líneas de corriente desde las rejillas de impulsión, los huecos de admisión y una malla cada 4 m. Criterios del
Libro Blanco de AEDICI (tabla 7-1). El caso queda junto al .FCStd. Orientativo: el CTE no lo pide.
**Cuadro de bomberos** (barra Garaje): clic junto al acceso; mando manual de la extracción de humos con prioridad
sobre el cuadro de mando y la central de CO (SI 3-8). Va al BC3.

**Salida del aire** (barra Garaje, paso de Pasos): eliges cada extractor y por dónde sale su aire. *Cubierta*: a
3 m de tomas, ventanas y zonas con personas (HS 3, 3.2.1.4); en Madrid, además, 1 m sobre el edificio propio y los
de 15 m y, con un torreón u otro obstáculo, a 2 veces su altura o 1 m por encima (OCAS anexo I). *Zona pisable*
(OCAS art. 20.2): flujo vertical, boca a 2,5 m, 15 m al hueco receptor y protección en 2,5 m. *Calzada* por rejilla
(art. 20.3): solo bajo rasante y a 4 m/s como mucho (te dice el área mínima de rejilla). El botón «Igual para los
extractores que faltan» copia lo dicho a los que siguen sin decir. Pide solo los datos de
cada caso y el recuadro amarillo te dice en vivo si cumple; Comprobar CTE lo recoge.

**Ventilación natural del garaje** (columna *Ventilación* de Datos del garaje = natural, HS 3 3.1.4.1): sin
extractores. Con «Rejilla de admisión natural» RedAire te pregunta antes del clic la **función** (mixta; o admisión
y extracción si la planta tiene ≤ 5 plazas y ≤ 100 m²), la **fachada** (A, B opuesta o equidistante) y la altura.
Comprobar CTE mira mixtas en A y B, 8·qv cm² en cada fachada (tabla 4.1), ningún punto a más de 25 m de una mixta
(en línea recta sobre la zona de garaje), la equidistante si A y B distan más de 30 m (± 5 %), en garajes pequeños
la separación de 1,5 m entre bordes, y si es **aparcamiento abierto** (DB-SI); si no, pide control de humo.
**Robotizado** (casilla en Datos del garaje): 3 ren/h de extracción de humo (SI 5-2.2), 1 ren/h permanente,
admisión abajo y cuadro de mandos fuera (ordenanza de robotizados de Madrid de 2011).

**Cuadro eléctrico de mando** (barra Garaje): clic donde va. *Arranque* (variador, estrella-triángulo, arrancador
suave, directo), *ControlHumo* (prioridad de incendio, SI 3-8) y *Ventiladores* (0 = todos los del garaje) en
Propiedades; *Modelo* DEMARO por defecto (añade la referencia). Partida en el BC3 (RA5, ud, sin precio).

## Ambiente as-built de garaje (barra Edificio → Ambiente del proyecto)

Para un proyecto de garaje **ya hecho**: sacas de su DWG los conductos (con su medida) y las rejillas (con su
caudal) como una red de RedAire de verdad, y con ella mides la chapa y las rejillas, la calculas tal cual está,
compruebas la normativa y el barrido del aire (CFD), y haces modificados con los botones de siempre. El panel
«Pasos» te lleva en orden: plantas con su DWG, datos del garaje, capas, reconstruir, extractor, calcular, comprobar
y medir.

**Capas de la instalación** (barra As-built): en la planta activa te propongo qué capas son conductos de
extracción, de impulsión, etiquetas (medidas como «950 x 350» y caudales) y rejillas, y lo corriges. Si el plano
trae varias copias de la planta (los export de Revit traen la de arquitectura y la de instalación una al lado de
otra), eliges la de la instalación con dos clics; si no, se contaría dos veces. Te pregunta también la altura del
eje de los conductos (propone la de trabajo de la planta; solo cambia dónde se dibujan, no los m²).

**Reconstruir conductos y rejillas** (barra As-built): crea una línea de conducto por tramo, con su circuito y su
medida **bloqueada** como en el plano, y una rejilla por cada una del plano, con su caudal, conectada al conducto.
Si la instalación está dibujada a otra escala (por ejemplo ×2), te lo dice y la reconstruye a tamaño real. Lo que
no puede leer (un tramo sin etiqueta, una rejilla sin caudal) sale en una lista: no supone nada. Puedes volver a
pulsarlo: rehace lo reconstruido de cada planta.

**Alinear la red con la planta** (barra As-built): si la red quedó sobre la copia de la instalación, pincha un punto
que reconozcas junto a ella (la esquina de un pilar) y el mismo punto en la planta de arquitectura: la red se mueve
entera, con sus rejillas y ventiladores. Así la zona de garaje, las zonas de extracción y el CFD usan la planta
buena.

**Medición de chapa y rejillas** (barra As-built): m² de chapa de los conductos rectangulares (UNE 100716), metros
de conducto circular (UNE 100717) y rejillas por medida, por planta y en total, sacados del plano; «Guardar CSV…» lo
guarda para Excel. Tras calcular, el BC3 y el informe salen como en cualquier red.

## Vigas y pilares (barra Edificio)

Con la planta activa: **viga** = clic en el inicio y el final de su eje (ancho y descuelgue bajo el techo en el
panel); **pilar** = clic en su centro (lados a × b o Ø). También «Tomar del DXF» con sus contornos cerrados
seleccionados. Al **Dibujar conducto**, el recuadro amarillo avisa si el tramo atraviesa un pilar o pasa bajo una
viga, con el alto máximo de conducto que cabe (holgura 50 mm, criterio RedAire). Salen en *Interferencias*.
Techo: suelo + altura libre de la planta o, sin ella, el suelo de la de encima.
**Saltar vigas** (casilla de *Dibujar conducto*, marcada por defecto): si el tramo que pinchas choca con una viga,
RedAire mete el salto solo: baja 300 mm antes, la pasa por debajo con 50 mm de holgura y sube 300 mm después
(alto del conducto: el fijado en el panel o 300 mm). Los codos salen solos al calcular.
**Altura libre de paso** (*AlturaLibrePaso* de cada planta, 2200 mm por defecto: CTE DB-SUA 2, 1.1; en garajes,
la de la ordenanza; Madrid, NN.UU. del PGOUM art. 7.5.14: 2,30 m en el garaje y puntualmente 2,10 m bajo
conductos o equipos de ventilación, sin bajar de los 2,20 m del CTE en zonas de circulación): el recuadro amarillo avisa al dibujar si el conducto la rompe; el salto bajo viga aplana el
conducto para respetarla (o dice que no cabe); al calcular, el alto se limita para respetarla y *Comprobar CTE*
del garaje la comprueba.
**Montante entre plantas** (barras Trazado y Trazado garaje, junto a Sacar ramal; paso opcional de Pasos), como en
EasyDuct y para cualquier circuito (extracción, admisión, impulsión…): en el cuadro eliges circuito, planta y cota
de origen, planta y cota de destino (por defecto, la altura de instalación de cada planta) y, si quieres, la
sección; luego un clic en la planta de origen. Si pinchas cerca de un conducto a esa cota se engancha a él (a su
final o con una te), y en la planta de destino igual; si no hay conducto, el recuadro te dice que lo traces desde
el extremo del montante (R, T). Codos, cálculo y medición en el BC3 salen solos. Dentro de *Dibujar conducto*
siguen U / D y «Montante hasta esta planta» para hacerlo sin soltar el trazado.
**Pantalón**: si bajo la viga o por la altura libre ningún conducto de la serie (UNE-EN 1505 y relación de aspecto
de la red) lleva el caudal, el cálculo lo abre en **2 conductos en paralelo** («2×(800x200)», Q/2 cada uno,
separados 100 mm) con su bifurcación y su unión en Y (K de SMACNA 14-14A / 14-13A por pierna: HIPÓTESIS, verificar
con el fabricante), chapa y cuelgues de los dos, pieza en la medición UNE y en el BC3. Mira el ancho disponible.
Al **calcular**, los tramos que pasan bajo una viga se dimensionan con alto ≤ el que cabe (más planos; si un
circular no cabe, rectangular); si no cabe ninguna medida, o el eje choca con la viga o atraviesa un pilar, aviso.
Con un **IFC de estructura** abierto en FreeCAD (objetos con IfcType Beam / Column): botón «Tomar del modelo BIM»
del mismo panel; sus vigas y pilares pasan al trazado (se ponen al día si vuelves a pulsarlo).

## Copiar o mover red (R, O)

Guiado, como en EasyDuct (el recuadro amarillo dice el paso):

1. **Qué copias:** pincha un conducto y se coge su red entera (tramos, rejillas, compuertas y ventilador).
   O selecciona a mano antes (Ctrl+clic o recuadro) o pulsa «Usar la selección».
2. **Opciones y punto base:** Copiar o Mover, planta de destino, giro (0/90/180/270°) y simetría; pincha el
   punto base (p. ej. la boca del ventilador).
3. **Destino:** la vista previa gris sigue al ratón; clic y queda copiada y calculada.

Retroceso vuelve un paso; Esc cancela. En otra planta queda a la misma altura sobre el suelo. Con su equipo
o en otra planta sale como **red independiente**; un trozo de conducto sin equipo en la misma planta se suma
a la red de su circuito.

## Deshacer y rehacer

**Ctrl+Z** deshace y **Ctrl+Y** rehace (o Editar → Deshacer / Rehacer de FreeCAD, que dice qué paso es). Cada
botón de RedAire es **un solo paso** con su cálculo dentro: un Ctrl+Z quita el conducto dibujado, la red copiada,
el montante o las rejillas repartidas, y deja los resultados como estaban antes.

## Exportar a DXF y a IFC

**Etiquetas y plano DXF** (R, E): un cuadro guiado te pide 1) las plantas, 2) las capas además de los conductos
(zona de garaje, vigas y pilares, ventiladores, silenciadores/compuertas/piezas, admisión natural, detección CO/NO₂,
cuadros eléctricos; las zonas Voronoi y el CFD van apagadas por defecto) y 3) la carpeta. Sale un DXF por planta
en las coordenadas del plano de arquitectura (insértalo como referencia en el origen), cada cosa en su capa
RA_*, con **marcas cortas** junto a cada elemento y la **leyenda aparte** (conductos, terminales y una tabla de
garaje, equipos y accesorios con marcas y unidades). Los montantes salen en la tabla de conductos.

**Plano conjunto (arquitectura en gris)** (barra Documentos; también en RedAgua): por cada planta, un DXF y un PDF con el plano
de arquitectura en gris y encima las instalaciones de todos los sistemas, cada uno en su color y con leyenda.
- **Qué eliges**: plantas, sistemas, el color de cada uno (se recuerda), el gris (claro, medio u oscuro), papel, escala y si
  salen los textos del plano.
- **El plano de base** puede ser DXF, DWG, PDF o IFC. Salen las capas que se ven en la planta (*Capas…* en el panel Plantas). De un
  IFC sale la planta cortada a la altura elegida al cargarlo. El archivo original no se toca.
- **DXF**: en milímetros y en las coordenadas del plano de arquitectura. Ya lleva la arquitectura dentro, en capas que empiezan
  por ARQ_. Para cambiar el gris, cambia el color de esas capas. Los rótulos van en capas aparte, acabadas en _TXT.
- **Al imprimir el DXF**, usa una tabla de plumillas en color (acad.ctb). Con monochrome.ctb el gris sale negro.
- **No salen** los sombreados, las cotas ni las curvas spline o elipses del plano de arquitectura; si hay de estas últimas, avisa.
- En planta van la medida de cada conducto y el nombre de los equipos. De RedAgua salen por separado suelo radiante, colectores,
  mandos, red general, agua caliente y fría, fancoils, desagües y máquinas, con sus códigos. Si tapan el plano, quita alguno. El resto de datos está en los planos de cada sistema.

**Exportar IFC** (R, I): el cuadro enseña lo que va a salir (tramos, montantes, pantalones, tramos con medida
bloqueada, piezas, terminales, ventiladores, silenciadores, detección, cuadros, admisión natural, zonas y
estructura) y si quieres las zonas de garaje como **IfcSpace** y las vigas y pilares dibujados en RedAire (los
tomados del modelo BIM no se duplican). Al aceptar calcula, genera el modelo BIM y exporta IFC4 con un sistema por
circuito; cada tramo lleva caudal, medida, «Bloqueo», «Pantalon» y «Montante», y el ventilador su clase de
humos (F300 60…), montaje, ubicación y accesorios. Ya no hace falta pulsar antes «Generar modelo BIM».

**Toda la documentación** (barra Documentos; paso de Pasos en garaje): un solo cuadro con la carpeta y lo que sale
(todo marcado). Calcula y saca el informe, el BC3, un DXF por planta con las capas por defecto y el IFC con las
zonas como IfcSpace y la estructura propia, sin un cuadro por documento, y al final dice qué ha salido y qué no
(con su motivo). Para elegir plantas, capas u opciones, usa el botón de cada uno.

**Encadenar pasos** (casilla del panel Pasos, marcada por defecto): cuando el paso que toca queda hecho y cierras su
herramienta, se abre sola la del paso siguiente (sigue preguntando lo que necesita). Desmárcala para ir pulsando tú
cada paso.

## Texto y cotas en el plano (R, 3 · R, 4)

**Texto en el plano** (R, 3, barra Documentos), como «Insertar texto» de EasyDuct: escribe el texto (Intro = otra
línea), elige tamaño (normal, grande o muy grande, sobre la altura de las etiquetas) y giro, y pincha dónde va (su
centro); cada clic pone otro igual y Esc termina. Sale en la vista, en el DXF de su planta (capa RA_TEXTOS) y en las
láminas con cajetín. Cada texto es un Ctrl+Z.

**Medir y acotar** (R, 4, barra Documentos), como «Medir» y «Poner cota» de EasyDuct: pincha el primer punto y el
segundo (se enganchan a las esquinas de la plantilla) y RedAire dice la distancia en el panel; el tercer clic coloca
la línea de cota a ese lado. Marca «Solo medir» para no dejar cota. Unidad de la cota: m (5,23), mm o cm. Cota de
arquitectura con trazos a 45°; sale en la vista, en el DXF de su planta (capa RA_COTAS) y en las láminas con
cajetín. Retroceso quita el último punto, Esc termina, Ctrl+Z quita la última cota.

## Bloquear ancho o alto (R, 2)

**Bloquear medida (ancho / alto)** (barra Editar red), como en EasyDuct: pincha uno o varios tramos ya calculados
(se resaltan en amarillo; Retroceso quita el último), marca el candado del **ancho**, del **alto**, de los dos o
del **diámetro**, escribe la medida y pulsa **Aplicar y recalcular**: RedAire calcula la otra cota con ese bloqueo.
**Liberar** los devuelve al dimensionado automático. En Consultar, en la tabla de resultados y en el BC3/informe
sale «alto bloqueado», «ancho bloqueado» o «medida bloqueada». En la tabla de resultados también puedes escribir
en la celda Sección `500x?` (ancho), `?x300` (alto), `500x300` o `Ø250`. Un Ctrl+Z quita el bloqueo y su cálculo.

## Ruido (R, 6)

**Ruido (vecinos y locales)** (barra Cálculo), guiado. Arriba eliges qué compruebas:

- **Ventilador al exterior** (el caso del garaje): pincha el ventilador. RedAire enseña su potencia sonora LwA
  por banda (63-8000 Hz) en aspiración, descarga y radiado, y de dónde sale: la ficha EasyVent del catálogo
  (FICHA), la estimada con las fichas de la serie (ESTIMADO) o la que escribas tú (8 valores de la ficha y «Usar
  este espectro»; se guarda en el ventilador, propiedad *EspectroLwA*). Elige qué boca da al exterior y dónde
  está (fachada, cubierta, rincón), el área acústica del vecino y el periodo (de noche manda), y pincha la ventana
  más cercana. Sale el nivel en ese punto frente al límite del RD 1367/2007 (anexo III, tabla B1). Si no cumple,
  RedAire propone el silenciador S&P SIL-CZ/CZO más corto que lo arregla, con su ΔP.
- **Rejillas en un local** (climatización): pincha las rejillas o difusores del local (Retroceso quita la última),
  luego dónde se escucha, y pon área, altura y materiales de suelo, paredes y techo (con «Falso techo o panel
  acústico» escribes el α de su ficha) y las personas: la reverberación sale por bandas con la UNE-EN 12354-6
  (tablas B.1 y C.1); si lo desmarcas, pones tú el tiempo de reverberación. Sale el nivel por el ruido propio de las bocas (su
  LwA de catálogo) más el del ventilador que llega por el conducto, frente al objetivo del anexo II (tabla B) o
  al límite de la tabla B2. El camino sigue la UNE-EN 12354-5:2024 (6.2.2.2 y anexo E): potencia del ventilador
  en el conducto, menos los silenciadores, el reparto en cada derivación y la reflexión final de la boca.

**Guardar en el plano** deja un punto RU-… con el nivel, el límite y CUMPLE / NO CUMPLE: sale en el DXF de su
planta (capa RA_RUIDO) y en las láminas. La potencia sonora de cada ventilador sale también en el informe y en
el IFC. Hipótesis: divergencia geométrica (ISO 9613-2) sin absorción del aire, del suelo ni pantallas; local con
campo directo y reverberado, con la directividad de cada boca por bandas según su área y su posición (VDI
2081-1:2022, ecuación 46 y tabla 15, en el eje de la boca); sin correcciones por tonos ni bajas frecuencias; cada codo de 60° o más
resta lo de la tabla 7-6 de la UFC 3-450-01 (documento público del Gobierno de EE. UU.; la UNE-EN 12354-5
remite a VDI 2081 o ASHRAE); los tramos rectos, 0 dB (del lado de la seguridad).

## Simular con el ventilador real (R, 7)

**Simular con el ventilador real** (barra Calcular climatización), guiado: no hay que seleccionar nada. El cuadro lista las
redes calculadas; eliges una y cómo está la red:

- **Sin equilibrar (como se monta)**: cada rejilla solo con su pérdida de catálogo. Las ramas cortas se llevan más
  aire y las largas se quedan cortas.
- **Equilibrada (con compuertas)**: con la regulación que propone «Equilibrar redes». Si el ventilador está bien
  elegido, cada rejilla da su caudal; si está sobrado, todas dan de más en la misma proporción.

Arriba sale dónde trabaja el ventilador (caudal y presión, frente a los de proyecto) y debajo la tabla de rejillas
con su caudal de proyecto, el real y la desviación, en rojo si pasa del ±10 %. El paso dice qué hacer: equilibrar,
cambiar el ajuste del ventilador o el modelo. Usa la curva del modelo de catálogo elegido o la curva que hayas
escrito en el ventilador (CurvaCaudal y CurvaPresion); sin curva, te dice cómo ponerla. Hipótesis: pérdidas
cuadráticas con el caudal (error del 1-2 % en el reparto) y piezas con su coeficiente de proyecto.

## Pérdidas térmicas del conducto (R, 8)

**Pérdidas térmicas del conducto** (barra Calcular climatización), guiado: no hay que seleccionar nada. Eliges la red y
pulsas **Verano** o **Invierno** (rellena aire tratado, ambiente del recorrido, local y humedad; cámbialos si tu
caso es otro). RedAire usa el aislamiento de la red (TipoConducto, MaterialAislamiento y EspesorAislamiento, o el
panel CLIMAVER) y da:

- la temperatura a la que llega el aire a cada boca y la parte de su potencia que se pierde por el camino (en rojo
  si pasa del 4 %); en retorno y extracción, la temperatura a la que llega al equipo;
- la pérdida de toda la red frente al 4 % de la potencia que transporta (RITE IT 1.2.4.2.1.1) y la que tendría
  con el aislamiento mínimo del RITE (con más de 70 kW no puede ser mayor, IT 1.2.4.2.2);
- los tramos cuya cara exterior queda por debajo del punto de rocío del ambiente: condensan.

Si no cumple, el paso te dice qué cambiar (tipo de conducto o espesor). Hipótesis: régimen permanente, aire a
20 °C en el interior, piezas y rejillas sin pérdidas propias, y emisividad 0,05 en aluminio y 0,25 en chapa
galvanizada (VERIFICAR con la ficha).

## Más herramientas

**Pasos: dibujar la red guiado**: panel con los pasos en orden (equipo, conducto, ramales, rejillas, calcular,
revisar); resalta el que toca y cada paso es un botón.

**Conectar terminales sueltos**: une al conducto más cercano las rejillas y difusores que estén fuera de la ruta
(los seleccionados o, sin selección, todos) y recalcula.

**Despiece de taller y materiales**: calcula y saca la lista de materiales (chapa por espesor, tubo por Ø, piezas,
cuelgues, rejillas) y el despiece de piezas con marca, medidas, espesor y peso.

**Colocar difusores**: pincha en la ruta donde va cada difusor (en un extremo o a mitad de tramo); pide el caudal
y calcula. Para elegir modelo y conectarlo con su plenum, usa Colocar y conectar.

**Calcular red**: calcula la ruta dibujada con sus terminales (crea la red si falta) y muestra los resultados.
Casi nunca hace falta: cada herramienta calcula sola al terminar.

**Ver resultados**: panel de resultados (tramos, piezas, terminales), donde se fija una medida escribiendo en la
celda Sección, y desde donde salen el BC3 y los informes.

**Ejemplo: oficina**: documento nuevo con una red de ejemplo (UTA y 7 difusores) ya calculada, para probar.

**Ayuda y versión**: manual completo, versión instalada y búsqueda de actualizaciones.

**Interferencias y pasos de muro**: cruza los conductos con otras redes, pilares, vigas, equipos y sólidos de
otros oficios; marca cada choque en rojo y lista los pasos de muro con su hueco (CSV para Excel).

**Ambiente del proyecto**: elige el tipo de proyecto (garaje, viviendas, climatización…); en garaje prepara el
circuito de extracción, los datos de planta, el reparto del caudal y la comprobación.

**Repartir caudal del garaje**: reparte entre las rejillas de extracción de cada planta el caudal exigido por el
criterio de la planta (CTE DB-HS, DB-SI, OCAS o REBT) y pone caudal y medida a las de admisión natural. Si una
planta tiene varias redes de extracción, un cuadro te deja elegir el reparto entre ellas (*RepartoRedes* de la
planta): **automático**, cada red lleva el caudal de la superficie de la zona de garaje que sirve (sin zona
dibujada, por su número de rejillas), o **manual**, pones tú el caudal de cada red (*CaudalRed*). Dentro de cada
red, a partes iguales en sus rejillas.

**Rejillas a lo largo del conducto** (barra Trazado garaje): pincha el conducto y RedAire propone cuántas rejillas
y dónde, el mayor de: 1 cada 100 m² de la zona que sirve el conducto (la parte de la zona de garaje más cercana a
él que a los otros conductos), menos de 10 m entre ellas (HS 3 3.1.4.2-3) y que cada una tenga una medida de
catálogo con 4·q cm² que quepa en la cara (tabla 4.1). Las reparte a partes iguales de superficie y lo comprueba
con el Voronoi: si alguna zona pasa de 100 m², añade una. En la vista ves un círculo por rejilla y su zona (verde
o rojo) y una flecha hacia donde mira cada una. **Cara automática** (por defecto): cada rejilla mira al lado con
más zona de su Voronoi; si el conducto va por el centro (cada lado con 35 % o más), dos enfrentadas en la misma te
con la mitad de caudal; nunca mirando a un muro, un pilar o el canto de una viga a menos de 1 m (si los dos lados
están tapados, abajo). Son criterios RedAire, no de norma; el panel dice por qué cada una. Si eliges la cara a mano
(laterales alternas, izquierda, derecha o abajo), avisa de las que quedan tapadas; el imán también lo avisa en vivo.
Puedes cambiar el número, el modelo, la cara y el LwA;
Aceptar las pone, las conecta y calcula (Ctrl+Z las quita). Luego, Repartir caudal y, si quieres, el barrido con
el CFD. Para ponerlas a mano sigue el imán.

**Colocar extractor**: clic donde va (o en el extremo de un conducto); lo que dibujes desde él es extracción. Pide
catálogo, clase de humos (F300 por defecto, CTE DB-SI SI 3-8) y montaje. Con «Igual para los siguientes
extractores» (marcado) no vuelve a preguntar: los siguientes de la misma función, en plantas con el mismo control
de humo, copian el ajuste y lo dicen en la barra de estado. Para que pregunte otra vez, desmarca *RepetirAjuste*
en el ventilador.

**Colocar impulsor**: clic donde va; lo que dibujes desde él es admisión mecánica (con control de humo, la
aportación no pasa de 120 l/s·plaza, SI 3-8).

**Rejilla de admisión natural**: clic donde va cada persiana (KOOLAIR 210-TA o manual con su % de área libre);
Repartir caudal le da caudal y medida, y cuenta en Comprobar CTE y en el BC3.

**Pieza especial**: pincha el codo o el cambio de sección y elige codo de radio, de gajos, a inglete, transición
o K de catálogo; su K sustituye a la automática.

**Sala de ventiladores**: para salas pequeñas con las piezas muy juntas. Pincha las esquinas de la sala (o I y un
clic dentro, con el plano; o selecciona antes una polilínea cerrada) y confirma su altura libre. RedAire saca cada
pieza a su medida real (ventilador con sus accesorios, codos, reducciones, tes, compuertas, silenciadores) y la
lista en el orden del aire: rojo si se mete en un muro, el techo o el suelo, o choca con otra pieza, un pilar o una
viga (choque físico, no norma); ámbar si RedAire la tuvo que achicar (radio reducido, codo de tacón, compuerta que
no cabe entera). Pincha una fila para verla, «Pieza especial aquí» para cambiarla y «Repasar» para volver a
mirar. «Detalle DXF de la sala»: planta con el contorno de la sala, cortes A-A (por el ventilador) y B-B con suelo,
techo y muros, y una marca por pieza con su leyenda.

**Vertical del extractor hasta cubierta** (barra Trazado garaje, Pasos): eliges la planta y la cubierta y haces clic
en el extractor. La vertical sale de la boca de descarga de la caja; con varias cajas en paralelo (EnParalelo), de
un colector que junta sus bocas (400 mm de fondo, criterio RedAire). El tramo que cruza la caja no es conducto: ni
roza, ni se dibuja, ni se mide. La vertical y la salida a la atmósfera se suman a la presión del extractor y cuenta
los forjados que cruza; el foseado o el conducto EI, con «Conducto EI».

**Cuarto de ventiladores reconocido**: al colocar un extractor o un impulsor dentro de un cuarto cerrado del plano
(hasta 200 m²), RedAire saca su contorno de los muros y te pregunta si es la sala de ventiladores. Si el plano tiene
rótulos como «a plenum», «extracción forzada» o «cuarto de ventilación» dentro o junto al cuarto, te lo dice y
propone «Sí» en la pregunta de sala-plenum. Luego te pide la altura libre y si es sector. Nunca la marca sin
preguntar. En as-built, la reconstrucción avisa de los tramos que acaban en «a plenum».

**Sala-plenum** (casilla en la revisión de la sala, o «Sí» al crearla): el ventilador aspira de la sala y el
conducto descarga en ella. El cálculo corta la red en el muro (descarga ζ = 1) y saca de la medición lo de dentro.
Las filas ◆ comprueban la sala en ámbar (avisos, no norma): velocidad del conducto de entrada n veces menor que la de
la boca (n = 1,5: la descarga pierde como mucho el 44 % de la presión dinámica de la boca) y aire en la sala ≤ 25 % de
la velocidad en la boca (editables: NEntrada y PctSala), 1 diámetro libre delante de la boca (AMCA) y chorro que no
apunte a la boca. Si apunta, dice a qué velocidad le llega (chorro libre, ASHRAE) y qué n haría falta: casi siempre
más de 10, así que lo que funciona es desviar el hueco o poner un deflector. Si en la sala aspiran dos o más cajas
iguales (p. ej. «E-1 (x2)»), pon su número en la propiedad **EnParalelo** del ventilador: cada caja se selecciona a
Q/n, cada boca lleva Q/n, el BC3 cuenta n ud y Comprobar CTE cuenta n extractores (UNE 100166 5.3-9). Se dibujan
las n cajas una al lado de otra, a 500 mm (LadoParalelo: izquierda o derecha mirando en el sentido del aire), y
cada una es un IfcFan. El ventilador va inmerso F300 60 y la sala es E300 60, o EI 60 si es sector (DB-SI SI 3-8).
«🌀 CFD de la sala» calcula el aire de la sala con OpenFOAM y abre una imagen con plantas y corte.

**Comprobar CTE del garaje**: informe por planta (HS 3 3.1.4.2 y SI 3-8: caudal, aberturas, separación < 10 m,
2/3 cerca del techo, dos redes, F300 60, detección) con CUMPLE / NO CUMPLE / PENDIENTE y su fuente.

**RedAgua**: las tuberías de agua son un banco aparte, en el desplegable de bancos de FreeCAD. Tiene dos ambientes **en pruebas**: Suelo radiante, con la bomba de calor y los fancoils, probado solo con viviendas inventadas, y PCI, de momento con las BIE. Revisa el resultado antes de usarlo en una obra. Los demás están en preparación. En RedAire, un garaje no enseña las barras de climatización.

**Suelo radiante** (RedAgua): crea la planta y carga su plano en «Plantas y planos», y sigue uno de estos dos caminos.
«Del plano y las cargas, todo»: elige la lista de cargas por sala (Excel o CSV) y la carpeta; lee salas, puertas y muebles, pregunta lo que falte y entrega
planos, DXF, tablas, medición, BC3, memoria e IFC.
A mano, con los botones en orden: «Colector» (dos clics), «Mueble o zona sin tubo», «Espiral de una sala» (dentro de la sala y en su puerta), «Mover un
termostato», «Calcular circuitos», «Mediciones y materiales» y «Exportar IFC». Al cambiar el paso o mover un mueble se rehace todo.

**Bomba de calor y red general** (RedAgua, suelo radiante): después de trazar los circuitos, pincha dentro de la casa la pared de fachada donde va la
unidad interior, con su depósito de ACS, y luego fuera, detrás de esa pared, donde va la exterior. Sale la máquina que hace falta (el calor que lleva el
agua del suelo a la temperatura exterior de proyecto más el ACS del CTE), la ida y el retorno hasta cada colector con su diámetro, pérdida y aislamiento,
las llaves, el vaso y el llenado. Si algún baño o la cocina queda a 15 m o más de tubo del depósito, sale también el retorno de agua caliente con su bomba. La unidad interior tiene que mirar a los colectores. El depósito se comprueba con la
UNE-EN 12831-3 y el tubo de agua caliente con la UNE 149201. En sus propiedades se cambian la máquina, los dormitorios, los aparatos con agua caliente de cada
local, la altura de la sonda del depósito y las alturas del tubo. La situación y el recorrido son una propuesta: léete los avisos antes de darla por buena.

**Fancoils para refrescar** (RedAgua, suelo radiante): después de colocar la bomba de calor, elige la lista de cargas de verano (una columna con la sala y otra con la
refrigeración total; mejor también la sensible y una fila «Simultánea») o escríbelas a mano, y marca las salas. Sale en cada una el fancoil más pequeño que llega, en
el tabique que tiene un baño o una cocina al otro lado, con su agua fría, su desagüe y su mando. Para cambiar marca, tipo, modelo, tabique o salas, pulsa otra vez el
botón. Por ahora son de pared, y el tabique tiene que arrancar del pasillo donde está la unidad interior. En verano la válvula VF1 manda el agua a los fancoils y no al suelo.

**Memoria de cálculo** (RedAgua, suelo radiante): al entregar sale también `memoria_de_calculo.pdf` (y su tabla en CSV). Cada cálculo, de MC01 en adelante, dice
su norma y apartado, cómo se hace, lo que supone y, pieza a pieza, sus datos, su resultado, lo que se le exige y si cumple. Empieza por lo que hay que mirar.
Los códigos son los del plano, y en el IFC cada pieza lleva lo mismo en su grupo `RedAgua_MC01`, `RedAgua_MC02`… REVISAR no es incumplir una norma: es no llegar
a una recomendación o a un criterio propio.

**Sector y BIE** (RedAgua, PCI): en cada planta, elige BIE 25 o 45 y la manguera, y pincha dentro del sector. Saca su contorno del plano y marca sus puertas en gris:
pincha las que son salida del sector, o el borde si falta alguna. Si el plano no se cierra, di qué capa son los muros o marca tú las esquinas. Propone las BIE a 5 m o menos
de cada salida y pinta en rojo lo que la manguera (más 5 m de chorro) no alcanza andando, sin atravesar paredes.

**Poner o mover una BIE** (RedAgua, PCI): pincha una BIE y luego su sitio, o una pared para añadir otra. Si el plano no da esa pared (un tabique o un cuarto que no cierra), pide un segundo clic hacia dónde mira. Lo que cubre se rehace al momento.

**Cuarto de bombas y tubería** (RedAgua, PCI): pincha el cuarto de bombas y, si hay varias plantas, por dónde sube o baja el tubo. Traza la tubería hasta cada BIE con
sus diámetros, y avisa si choca con un conducto de RedAire o si va por dentro de una pared.

**Por dónde pasa la tubería** (RedAgua, PCI): pincha, en orden, los puntos por los que quieres que pase el tubo común. Se vuelve a trazar por ellos.

**Depósito, aspiración y bomba** (RedAgua, PCI): los datos del cuarto de bombas. Lo que no sepas, déjalo sin rellenar y saldrá PENDIENTE. La bomba la elige del catálogo
(EBARA EVMS) o se escribe la curva de la ficha de otro fabricante.

**Calcular la red de BIE** (RedAgua, PCI): abre todas las parejas de BIE, y también cada una sola, con EPANET 2.2. Comprueba la presión mínima y máxima en cada BIE (RIPCI), el depósito, la aspiración
y el grupo (UNE 23500), y dice qué cambiar si algo falla. Las tablas se guardan en CSV. Salen también en el plano conjunto. Todavía no hace medición, láminas propias, memoria ni IFC de las BIE, ni extintores.

## Numeración

| Elemento | Al calcular | Al copiar |
|---|---|---|
| Tramos y piezas | Se renumeran en cada cálculo | Se renumeran al calcular |
| Terminales (R-01, B-01, DL-01…) | Conservan su rótulo | Siguiente número libre |
| Equipos | Conservan su rótulo | Siguiente número libre |
| Redes | Toman la planta de sus líneas | «… 2» |

No cites un tramo por su número hasta el cálculo final.

## Catálogos

| Tipo | Modelos |
|---|---|
| Rejilla impulsión | KOOLAIR 20-DH, 20-SH |
| Rejilla retorno / extracción | KOOLAIR 20-45-H, 22-5, 22-5-I (la 22-5 sale de partida en garaje y zonas comunes), 25-H y 25-H-MI (exterior; -MI con malla antiinsectos) |
| Rejilla en conducto circular | KOOLAIR 21-DVC, 21-SVC |
| Difusor rotacional | KOOLAIR DF-RA, DF-RO, DF-RQ |
| Difusor lineal con plenum | KOOLAIR DF-LIT-E-4.0 (impulsión, vertical, retorno, 4.0-R) |
| Boca | KOOLAIR KVE, KVE impulsión, GPD, GPDI, BEAK |
| Toma exterior | KOOLAIR 210-TA, 25-H |
| Rejilla intumescente | KOOLAIR V60 (EI 120) |
| Compuerta cortafuegos | KOOLAIR FDR-3G (circular DN 100-1000) y FDS-3G (rectangular 100x100 a 1200x800), EI 120 S |
| Ventilador | S&P CVHT, CHGT, CHAT-N (15 modelos: 4, 6 y 4/8 polos), TD-SILENT, TD-SILENT ECOWATT, TD EVO ECOWATT (150 y 200), CAB-150 ECOWATT, CVAB-315 ECOWATT, IRB (11) e IRT (9) de bajo perfil rectangular, IRB-355 ECOWATT; Casals BOX-RLF (16 modelos 400ºC/2h: 4, 6 y 4/8 polos) |
| Silenciador circular | S&P SIL-CZ, SIL-CZO (Ø 400-1600); Casals SIL-C, SIL-CN (Ø 250-1250); L = 1; 1,5 y 2·Ø |
| Recuperador | S&P CAD-COMPACT, Luymar UR-EC, ARFIT ECOEVO 3 |
| Fancoil | Daikin FWD (frío; calor FWD-AT y FWD-AF) |

Cualquier terminal admite *manual* (caudal, ΔP y LwA a mano). Lo que no esté aquí, en tu **Biblioteca propia**.

## Biblioteca propia (R, 5)

**Biblioteca propia (rejillas y ventiladores)** (R, 5, barra Edificio), como las bibliotecas de EasyDuct: tus
rejillas y ventiladores de cualquier fabricante, sacados de su ficha. Se guardan en tu carpeta de usuario de FreeCAD
(`RedAire/biblioteca`), no se borran al actualizar RedAire y salen en los desplegables (*Modelo* de las rejillas,
*Catálogo* de los ventiladores) y en el cálculo como los de serie.

- **Nueva rejilla**: modelo, tipo (rejilla, para conducto circular, difusor, boca) y circuito; y por cada medida
  (LxH en mm) el **área efectiva Ak** (cm²), el **caudal mínimo y máximo** de la ficha y la **ΔP a caudal máximo**
  (y, si la ficha los da, ΔP a caudal mínimo, **LwA** y **alcance**). Con dos puntos por medida RedAire calcula
  como con las de serie: ΔP ∝ Q² (si no diste la del mínimo), Vk = Q / Ak, LwA +50·log Q y alcance ∝ Q. Sin LwA no
  puede elegir la medida por ruido (te avisa).
- **Nuevo ventilador**: familia (fabricante y serie) y modelo, clase de humos (F300 / F400: si falta, no se elige
  cuando la red pide desenfumado), diámetro, potencia y rpm; y una o varias **curvas de presión estática** (una por
  velocidad, frecuencia o ángulo), en m³/h, m³/s o l/s y Pa o mmca. Ves la curva dibujada mientras la escribes.
  «Auto» elige la curva más baja que cumple.
- **Pegar desde Excel / PDF**: copia la tabla (con o sin cabecera, con coma decimal o puntos de miles) y pulsa
  *Pegar*. El cuadro dice en cada momento qué falta y marca en rojo lo que no cuadra (área efectiva que no cabe en
  la medida, caudales al revés, curvas que suben, nombres repetidos); hasta que no esté bien no deja guardar.
- **Partir de uno de serie**: copia una rejilla de RedAire con otro nombre para ajustarla, o un ventilador con su
  mismo nombre: **tu curva sustituye a la de serie** (p. ej. la de tu ficha del selector EasyVent). Si borras la
  tuya, vuelve la de serie. Una familia propia que se llama como una de serie (S&P CHAT) suma sus modelos a ella.
- **Exportar / Importar archivo**: un .json por modelo para pasarlo a otro ordenador o a un compañero.

**Accesorios de ventiladores S&P**: casillas en *Propiedades → Accesorios* (acoplamientos, antirretorno,
viseras, persiana, antivibratorios…). Se dibujan, salen en el BC3 (sin precio) y en el IFC. Los de línea
retiran la caja. **Boca libre** (la que no lleva la red): RedAire pregunta si va libre, con conducto,
persiana, visera o rejilla (las del catálogo); se cambia en *Accesorios → BocaLibre*.

## Estado del cálculo

- **VALIDADO**: todo de tablas y catálogos, dentro de rango.
- **COMPLETO NO VALIDADO**: algún coeficiente genérico, fuera de rango o extrapolado (ver *Fuente*).
- **INCOMPLETO**: falta un dato (PENDIENTE). No se inventa ningún valor.
