# SPDX-License-Identifier: GPL-3.0-or-later
"""Modo guiado: qué paso toca para dibujar y calcular una red, y qué decir en cada momento.

Sin FreeCAD (se prueba sin pantalla). La GUI usa esto en dos sitios:

- **panel «Pasos»** (``gui/guide_panel.py``): lista fija de pasos (equipo → conducto → ramales →
  rejillas → calcular → revisar), con el que toca resaltado y un botón para hacerlo;
- **Dibujar conducto / Sacar ramal** (``gui/route_tool.py``): la frase grande del panel y de la barra
  de estado, que cambia según cuántos puntos se han pinchado y sobre qué está el ratón.

Aquí no hay datos técnicos: solo textos de interfaz y el orden de trabajo (el de EasyDuct: trazar
la red, poner rejillas y difusores sobre el conducto, calcular, informe).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Step:
    """Un paso del dibujo de una red."""
    key: str
    title: str
    help: str
    command: str            # comando de FreeCAD que lo hace
    optional: bool = False


#: pasos en orden de trabajo
STEPS: List[Step] = [
    Step("plantas", "Plantas y su plano (DXF, DWG, PDF o IFC)",
         "El asistente pregunta cuántos sótanos hay, la cota y la altura libre de cada uno (o la estima) y su "
         "plano: DXF, DWG, PDF (te pregunta página y escala) o IFC (planta y altura de corte; puede crear vigas, "
         "pilares y locales). Queda a la cota de su planta: el BC3 y las láminas salen por planta.", "RedAire_Floors",
         optional=True),
    Step("equipo", "Coloca el ventilador o la UTA",
         "Clic en la planta donde va el equipo: es el origen de la red.", "RedAire_Source"),
    Step("estructura", "Vigas y pilares",
         "Dibuja sobre el DXF las vigas (eje, ancho y descuelgue) y los pilares: al trazar, RedAire avisa si el "
         "conducto los choca.", "RedAire_Structure", optional=True),
    Step("conducto", "Dibuja el conducto principal",
         "Pincha en la boca del equipo y luego cada punto del recorrido. Codos y medidas salen solos.",
         "RedAire_Route"),
    Step("ramales", "Saca los ramales",
         "Pincha sobre un conducto: ahí sale la te. Luego los puntos del ramal.",
         "RedAire_Branch", optional=True),
    Step("montante", "Montantes entre plantas",
         "Planta y cota de origen y de destino, y un clic: la vertical queda enganchada a los conductos de las "
         "dos plantas.", "RedAire_Riser", optional=True),
    Step("terminales", "Pon rejillas y difusores",
         "Pincha donde va cada rejilla o difusor: se conecta solo al conducto más cercano.",
         "RedAire_Place"),
    Step("calcular", "Calcula la red",
         "Dimensiona, pone piezas y saca presiones. Se repite solo al terminar cada trazado.",
         "RedAire_Calculate"),
    Step("revisar", "Revisa los avisos",
         "Marca en rojo lo que no cumple; «Consultar» dice qué le pasa a cada elemento y cómo arreglarlo.",
         "RedAire_Warnings"),
    Step("informe", "Informe de cálculo",
         "Memoria con caudales, secciones, velocidades, presiones y piezas, con la fuente de cada dato.",
         "RedAire_Report"),
    Step("bc3", "Mediciones BC3",
         "Mediciones para Presto por circuito y por planta.", "RedAire_ExportBC3"),
    Step("equilibrar", "Equilibrar redes (opcional)",
         "Propone y dibuja las compuertas de regulación y aperturas para que cada rama tenga la misma presión.",
         "RedAire_Balance", optional=True),
    Step("sectorizacion", "Sectorización: compuertas cortafuegos (opcional)",
         "Busca los pasos por muros y forjados de sector y dibuja las compuertas EI que falten (CTE DB-SI SI 1).",
         "RedAire_FireDampers", optional=True),
    Step("compuerta_iman", "Compuerta cortafuegos a mano, con imán (opcional)",
         "Acerca la compuerta al conducto: se pega y salta al paso por el muro o forjado de sector con su EI; te "
         "dice la KOOLAIR FDR-3G o FDS-3G que va y su ΔP. Verde, clic; ámbar, elige la EI; rojo, aquí no.",
         "RedAire_FireDamper", optional=True),
    Step("interferencias", "Interferencias y pasos de muro (opcional)",
         "Cruza los conductos con otras redes, estructura y otros oficios; marca los choques y lista los huecos.",
         "RedAire_Clash", optional=True),
    Step("simular", "Simular con el ventilador real (opcional)",
         "Caudal real en cada rejilla con la curva del ventilador elegido, sin equilibrar y equilibrada; marca las "
         "que se salen del ±10 %.", "RedAire_Simulate", optional=True),
    Step("termico", "Pérdidas térmicas del conducto (opcional)",
         "Temperatura del aire en cada boca y calor perdido por el camino frente al 4 % del RITE; avisa de los "
         "tramos que condensan.", "RedAire_Thermal", optional=True),
    Step("ruido", "Ruido en locales y vecinos (opcional)",
         "Pincha las rejillas de un local y dónde se escucha, o el ventilador y la ventana del vecino: nivel "
         "frente al RD 1367/2007 y, si no cumple, el silenciador que lo arregla.", "RedAire_Noise", optional=True),
    Step("planos", "Plano DXF por planta (opcional)",
         "Cuadro guiado: plantas, capas y carpeta; marcas cortas y leyenda aparte.", "RedAire_Labels",
         optional=True),
    Step("ifc", "Exportar IFC (opcional)",
         "Cuadro guiado: enseña lo que va, calcula, genera el modelo BIM y exporta con un sistema por circuito.",
         "RedAire_IFC", optional=True),
]


#: pasos de un garaje (ambiente «garaje»): extractor en vez de UTA, rejillas de extracción, admisión
#: natural o por impulsor, y la comprobación CTE al final
STEPS_GARAJE: List[Step] = [
    Step("datos", "Datos del garaje",
         "Sin plantas, primero el asistente (sótanos, cota, altura libre y plano de cada uno: DXF, DWG, PDF o IFC); "
         "luego plazas, "
         "superficie útil, altura libre y si hay control de humo, "
         "en un solo cuadro.", "RedAire_GarageSetup"),
    Step("reconocer", "Reconoce el plano",
         "Te propongo qué es cada capa del plano (muros, pilares, puertas, plazas, coches, rótulos…) y por qué; lo "
         "corriges y aceptas. Se recuerda para el siguiente plano del mismo estudio.", "RedAire_ReadPlan",
         optional=True),
    Step("plazas", "Cuenta las plazas",
         "Busco las plazas en el plano (bloques de coche, recintos de plaza y rayas), las marco en la vista y te "
         "propongo el número de la planta para que lo confirmes.", "RedAire_CountParking", optional=True),
    Step("zona", "Marca la zona de garaje",
         "Pincha dentro del garaje (I: el contorno sale de muros, pilares y puertas del plano y eliges si se "
         "descuentan núcleos y pilares), pincha sus esquinas (Enter termina) o selecciona una polilínea cerrada. Su "
         "área pasa a la superficie útil de la planta.", "RedAire_GarageArea"),
    Step("estructura", "Vigas y pilares",
         "Dibuja sobre el DXF las vigas (eje, ancho y descuelgue) y los pilares (centro y sección): al trazar, "
         "RedAire avisa si el conducto los choca.", "RedAire_Structure", optional=True),
    Step("equipo", "Coloca el extractor",
         "Clic en la planta donde va el extractor: es el origen de la red de extracción. Luego eliges su "
         "catálogo (S&P CHGT…), la clase de humos y si va colgado o en el suelo.", "RedAire_GarageExtractor"),
    Step("conducto", "Dibuja el conducto de extracción",
         "Pincha en la boca del extractor y luego cada punto del recorrido; U / D para montantes. Con 15 plazas "
         "o más, dos redes por planta.", "RedAire_Route"),
    Step("ramales", "Saca los ramales",
         "Pincha sobre un conducto: ahí sale la te. Luego los puntos del ramal.",
         "RedAire_Branch", optional=True),
    Step("montante", "Montantes entre plantas",
         "Planta y cota de origen y de destino, y un clic: la vertical queda enganchada a los conductos de las "
         "dos plantas.", "RedAire_Riser", optional=True),
    Step("terminales", "Pon las rejillas de extracción",
         "Pincha el conducto: RedAire propone cuántas rejillas, dónde y hacia qué lado (1 cada 100 m², < 10 m, 4·q "
         "y Voronoi; nunca mirando a un muro, pilar o viga cercanos); cambias lo que quieras y Aceptar las pone. O ponlas tú una a una con «Colocar rejillas (imán)».",
         "RedAire_GrilleLayout"),
    Step("admision", "Pon la admisión: rejillas de aporte natural (o impulsor y su red)",
         "Clic donde va cada persiana de admisión natural (KOOLAIR 210-TA): «Repartir caudal» le pone "
         "caudal y medida. Con admisión mecánica, coloca el impulsor y dibuja su red.", "RedAire_GarageNatural"),
    Step("impulsor", "Admisión mecánica: coloca el impulsor (si la hay)",
         "Clic donde va el impulsor; te pregunta catálogo, si va inmerso en la zona de humos y el montaje. Luego "
         "dibuja su red de admisión desde él (Dibujar conducto). Con control de humo, la aportación no pasa de 120 "
         "l/s·plaza (SI 3-8 a).", "RedAire_GarageImpulsor", optional=True),
    Step("silenciador", "Silenciador junto al ventilador",
         "Pincha el conducto junto al extractor o impulsor: silenciador S&P SIL; su ΔP entra en el cálculo.",
         "RedAire_Silencer", optional=True),
    Step("accesorios", "Accesorios del ventilador",
         "Elige el extractor en la lista: acoplamientos F400, persiana de sobrepresión PER-CR, visera, antivibratorios…",
         "RedAire_FanAccessories", optional=True),
    Step("sectorizacion", "Sectorización: conducto EI en los pasos de sector (opcional)",
         "Busca los pasos por muros y forjados de sector. En la red de humos no van compuertas: el tramo queda con "
         "conducto EI 60 o más, foseado de placa rosa (CTE DB-SI SI 3-8 c).", "RedAire_FireDampers", optional=True),
    Step("conducto_ei", "Conducto EI: foseado o Jeremias en fachada (opcional)",
         "Pincha el tramo: interior, foseado de placa rosa; vertical por fachada a menos de 1,50 m de una ventana, "
         "conducto EI (Jeremias SV-FT). Te dice la EI que pide la norma y si lo elegido la cubre.",
         "RedAire_FireDuct", optional=True),
    Step("co", "Detección de CO / NO₂: detectores, central y paneles",
         "El cuadro te dice qué pide el municipio (Madrid y Alcobendas: CO + NO₂). Reparte los detectores en la "
         "zona de garaje (o ponlos a clic), luego la central y los paneles de alarma. Va al BC3 con el cableado.",
         "RedAire_GarageCO"),
    Step("mando", "Cuadro eléctrico de mando (DEMARO)",
         "Clic donde va el cuadro de mando y protección de los ventiladores; te pregunta el arranque.", "RedAire_FanPanel"),
    Step("bomberos", "Cuadro de bomberos",
         "Con control de humo: clic junto al acceso de bomberos.", "RedAire_FirePanel", optional=True),
    Step("vertical", "Vertical del extractor hasta cubierta (opcional)",
         "Eliges la planta y la cubierta (con su plano: Plantas → «Cubierta del edificio»; sin plano, cota estimada "
         "y avisada) y haces clic en el extractor: la vertical sale de su descarga (con varias cajas en paralelo, "
         "del colector que las junta), cuenta los forjados que cruza y su pérdida se suma al extractor. Luego "
         "«Conducto EI» para el foseado o el conducto EI.", "RedAire_RoofRiser", optional=True),
    Step("salida", "Salida del aire de cada extractor",
         "Eliges el extractor y por dónde sale su aire: cubierta, zona pisable o calzada por rejilla (en Madrid, "
         "OCAS art. 20). Te pide solo los datos de ese caso y te dice en vivo si cumple.", "RedAire_GarageOutlet"),
    Step("pendiente", "Suelo en pendiente",
         "Si el suelo no está todo a la cota de la planta (rampa, zona inclinada): marca la zona, su punto más bajo y "
         "el más alto. Al calcular, RedAire avisa donde bajo un conducto no quede la altura libre de paso.",
         "RedAire_FloorSlope", optional=True),
    Step("calcular", "Reparte el caudal y calcula",
         "Reparte el caudal exigido de cada planta en sus rejillas y en la admisión natural: calcula solo.",
         "RedAire_GarageDistribute"),
    Step("sala", "Sala de ventiladores: ¿caben las piezas? (opcional)",
         "Si colocaste el extractor dentro de un cuarto cerrado del plano, RedAire ya te propuso marcarlo (y si el "
         "plano dice «a plenum», como sala-plenum). Si no, pincha las esquinas de la sala (o dentro, con el plano) "
         "y su altura libre: cada pieza sale a su medida; "
         "rojo si se mete en el muro o el techo o choca, ámbar si RedAire la achicó. Cámbiala con «Pieza "
         "especial», «Repasar» y saca el detalle DXF de la sala. Si el ventilador aspira de la sala (sala-plenum), "
         "marca la casilla: la red se corta en el muro, RedAire comprueba la sala y «CFD de la sala» calcula su "
         "aire.", "RedAire_FanRoom", optional=True),
    Step("zonas", "Zonas de extracción (Voronoi)",
         "Dibuja la zona de cada rejilla de extracción: verde si ≤ 100 m² (HS 3); el punto más lejano es solo un dato.",
         "RedAire_GarageZones", optional=True),
    Step("cfd", "Barrido del aire (CFD, opcional)",
         "Comprueba que las rejillas barren la planta (zonas a menos de 0,10 m/s en rojo). Sin salir de RedAire: el cuadro instala OpenFOAM si falta, monta el caso de la planta (zona, vigas, "
         "rejillas con su alcance, admisión), lo calcula con su avance y dibuja velocidad, flechas, cortes y "
         "líneas de corriente.", "RedAire_GarageCFD", optional=True),
    Step("ruido", "Ruido del extractor en el vecino (opcional)",
         "Pincha el extractor y la ventana más cercana: nivel de la descarga al exterior frente al RD 1367/2007 "
         "(de noche manda) y, si no cumple, el silenciador S&P que lo arregla.", "RedAire_Noise", optional=True),
    Step("revisar", "Comprueba el CTE",
         "Informe por planta: CUMPLE / NO CUMPLE / PENDIENTE (HS 3 y SI 3), con su fuente.",
         "RedAire_GarageCheck"),
    Step("informe", "Toda la documentación: informe, BC3, DXF e IFC",
         "Un solo cuadro: carpeta y qué sale. Calcula y saca el informe, las mediciones BC3 para Presto, un DXF "
         "por planta y el IFC, y te dice qué ha salido. Para elegir plantas o capas, sus botones de Documentos.",
         "RedAire_AllDocs"),
    Step("bc3", "Mediciones BC3",
         "Mediciones para Presto por circuito y planta: conductos, rejillas, equipos, cuadros y CO (sale también "
         "con «Toda la documentación»).",
         "RedAire_ExportBC3"),
    Step("interferencias", "Interferencias y pasos de muro (opcional)",
         "Cruza los conductos con otras redes, estructura y otros oficios; marca los choques y lista los huecos.",
         "RedAire_Clash", optional=True),
    Step("planos", "Plano DXF por planta (opcional)",
         "Cuadro guiado: plantas, capas y carpeta; marcas cortas y leyenda aparte.", "RedAire_Labels",
         optional=True),
    Step("ifc", "Exportar IFC (opcional)",
         "Cuadro guiado: enseña lo que va, calcula, genera el modelo BIM y exporta con un sistema por circuito.",
         "RedAire_IFC", optional=True),
]


#: pasos de la ventilación de zonas comunes (ambiente «zonas_comunes»): locales sobre el DXF, sus datos, el
#: extractor, las rejillas y el aporte, repartir, informe con el criterio CTE
STEPS_ZONAS: List[Step] = [
    Step("plantas", "Plantas y plantilla DXF",
         "Si ya están (de otro ambiente del mismo proyecto), se aprovechan tal cual. Si no, el asistente: plantas, "
         "cota, altura libre y plano de cada una (DXF, DWG, PDF o IFC; del IFC salen también los locales de sus "
         "espacios).", "RedAire_Floors", optional=True),
    Step("locales", "Dibuja cada local",
         "Pincha dentro del cuarto (I: el contorno sale de los muros y puertas del plano), sus esquinas sobre el "
         "DXF por la cara interior de los muros (ves los m² mientras dibujas), o selecciona su polilínea cerrada: basuras, trasteros, CT, CGBT, contadores, RITI, bombas, "
         "grupo electrógeno, grupo de presión, sala de ACS, sala de reuniones, gimnasio, escalera protegida o "
         "vestíbulo de independencia (protección frente al humo).", "RedAire_Room"),
    Step("locales_datos", "Tipo y datos de cada local",
         "Un cuadro con todos: tipo, superficie útil (la del contorno o la tuya), altura, kVA del trafo, calor de "
         "los cuadros… Trasteros: cómo se ventilan y la separación de las aberturas de paso (1,5 m); escalera "
         "protegida: ventanas, conductos o presión diferencial. Sale al momento el caudal exigido (o lo que pide el "
         "humo), la admisión y el riesgo especial del DB-SI.",
         "RedAire_RoomSetup"),
    Step("equipo", "Coloca el extractor (si el local no es de ventilación natural)",
         "Eliges el local (solo los de extracción mecánica) y la serie que RedAire te propone con su caudal "
         "(S&P TD-SILENT o TD EVO ECOWATT en cuartos y trasteros, CVAB si es grande, IRB en el centro de "
         "transformación, CHAT en el grupo electrógeno); clic donde va. Basuras: extractor y conducto propios "
         "(HS 3, 3.1.2). Si todos los locales son de ventilación natural, salta al aporte de aire.",
         "RedAire_Source"),
    Step("recuperador", "Recuperador o impulsor de la sala de reuniones o del gimnasio",
         "Con «Recuperador» marcado en sus datos: eliges el local y clic donde va; deja un arranque en cada boca "
         "(impulsión, admisión, extracción y expulsión), sin engancharse a la red de otro extractor. Sin "
         "recuperador: el impulsor (toma de aire exterior), y lo que dibujes desde él es impulsión. Caudal por "
         "ocupación (RITE IT 1.1.4.2); el recuperador es obligatorio desde 0,28 m³/s, con eficiencia ≥ 73 %.",
         "RedAire_Recovery"),
    Step("conducto", "Dibuja el conducto de cada ventilador",
         "Pincha en la boca del extractor (o del impulsor: el conducto toma el circuito de la boca) y lleva el "
         "conducto hasta dentro del local. La subida a cubierta, con «Vertical hasta cubierta».", "RedAire_Route"),
    Step("ramales", "Saca los ramales",
         "Pincha sobre un conducto: ahí sale la te. Luego los puntos del ramal.", "RedAire_Branch", optional=True),
    Step("vertical", "Vertical hasta cubierta",
         "Elige de qué local o planta sale y a dónde llega (la cubierta con su plano: añádela en Plantas → "
         "«Cubierta del edificio»; sin plano, la cota es estimada y se avisa). Clic en el patinillo junto al "
         "conducto y clic en el plano de cubierta donde va la boca: cuenta los forjados que cruza y avisa de "
         "tomas a menos de 3 m (HS 3, 3.2.1.4).",
         "RedAire_RoofRiser", optional=True),
    Step("terminales", "Pon las rejillas dentro de cada local",
         "Pincha dentro del local: la rejilla se conecta sola al conducto más cercano del circuito elegido (junto a la "
         "punta del conducto, en la punta, sin te). Sala "
         "de reuniones o gimnasio: rejillas en la impulsión (KOOLAIR 20-DH de partida) y en la extracción (22-5); el caudal lo reparte "
         "«Informe y comprobación CTE».", "RedAire_Place"),
    Step("admision", "Aporte de aire: clic en el muro de cada local",
         "Eliges la rejilla: KOOLAIR V60 intumescente (pared con la zona común) o 210-TA / 25-H (fachada), y clic "
         "en el muro: va centrada y con su medida. Sin extractor, abajo y arriba (ventilación natural); con "
         "extractor, solo la admisión abajo.", "RedAire_RoomVent"),
    Step("silenciador", "Silenciador junto al extractor (opcional)",
         "Pincha el conducto junto al extractor: S&P SIL o Casals SIL-C/SIL-CN.", "RedAire_Silencer", optional=True),
    Step("sectorizacion", "Compuertas cortafuegos en los locales de riesgo especial",
         "Los locales de riesgo especial son sector: dibuja la compuerta EI t (i↔o) en cada paso de conducto por "
         "sus paredes (DB-SI SI 1, 3).", "RedAire_FireDampers", optional=True),
    Step("compuerta_iman", "Compuerta cortafuegos a mano, con imán (opcional)",
         "Acerca la compuerta al conducto: se pega y salta al paso por el muro o forjado de sector con su EI; te "
         "dice la KOOLAIR FDR-3G o FDS-3G que va y su ΔP. Verde, clic; ámbar, elige la EI; rojo, aquí no.",
         "RedAire_FireDamper", optional=True),
    Step("ruido", "Ruido del extractor (opcional)",
         "DB-HR: nivel en los recintos vecinos y al exterior frente al RD 1367/2007.", "RedAire_Noise",
         optional=True),
    Step("revisar", "Informe y comprobación CTE",
         "Reparte el caudal, calcula y abre el informe. Por local: superficie, tipo, criterio y apartado del CTE, caudal exigido y de proyecto, extractor, "
         "rejillas, aporte, riesgo especial y CUMPLE / NO CUMPLE / PENDIENTE. Sirve para la memoria.",
         "RedAire_RoomCheck"),
    Step("informe", "Informe de cálculo de la red",
         "Tramos, piezas, presiones y ventilador, con la fuente de cada dato.", "RedAire_Report"),
    Step("bc3", "Mediciones BC3", "Mediciones para Presto por circuito y planta.", "RedAire_ExportBC3"),
    Step("planos", "Plano DXF por planta (opcional)",
         "Los locales salen en su capa con tipo, m² y caudal.", "RedAire_Labels", optional=True),
    Step("ifc", "Exportar IFC (opcional)", "Cada local va como IfcSpace con su caudal exigido.", "RedAire_IFC",
         optional=True),
]


def _with_equipment(title: str, help_: str, drop=()) -> List[Step]:
    """Los pasos generales con el del equipo propio del ambiente (y sin los que no aplican)."""
    return [Step("equipo", title, help_, "RedAire_Source") if s.key == "equipo" else s
            for s in STEPS if s.key not in drop]


#: climatización (oficinas, residencias, viviendas): UTA o ventilador, recuperador o fancoil (botones en su barra)
STEPS_CLIMA: List[Step] = _with_equipment(
    "Coloca el equipo: UTA o ventilador, recuperador o fancoil",
    "Clic en la planta donde va el equipo: es el origen de la red. Ventilador / UTA con este botón; el recuperador "
    "(te pregunta la serie y hacia dónde miran sus bocas) y el fancoil, con los suyos de la barra de trazado.")
#: ventilación de viviendas (CTE DB-HS 3, VMC individual): locales de cada vivienda, sus datos, el extractor de la
#: vivienda, bocas en los húmedos, vertical a cubierta, repartir y comprobar HS 3
STEPS_VENT: List[Step] = [
    Step("plantas", "Plantas y su plano (DXF, DWG, PDF o IFC)",
         "El asistente: plantas, cota, altura libre y plano de cada una. Los locales se dibujan sobre él.",
         "RedAire_Floors", optional=True),
    Step("reconocer", "Reconoce el plano",
         "Te propongo qué es cada capa (muros, puertas, ventanas, rótulos de locales…) y por qué; lo corriges y "
         "aceptas. Se recuerda para el siguiente plano.", "RedAire_ReadPlan", optional=True),
    Step("locales_plano", "Locales desde el plano",
         "Dos esquinas que abarquen una vivienda: leo sus rótulos (DORMITORIO, SALÓN, COCINA, BAÑO…), saco el "
         "contorno de cada local y te propongo la tabla con tipo y área. Al aceptar se crean.", "RedAire_DwFromPlan",
         optional=True),
    Step("viviendas", "Dibuja los locales de cada vivienda",
         "Te pregunta la vivienda (y sus dormitorios si es nueva); pincha dentro de cada local (I: el contorno sale "
         "del plano), sus esquinas sobre el DXF o selecciona su polilínea, y elige el tipo: dormitorio, salón, "
         "cocina, baño, aseo, lavadero, pasillo.", "RedAire_DwRoom"),
    Step("viviendas_datos", "Datos de las viviendas",
         "Dormitorios (tabla 2.1), bocas Siber BE o S&P ALIZE BAR, aireadores Siber EA y dónde va el conducto (4.2.2: "
         "junto a un local habitable, en cubierta u otro). Ves caudales, aberturas de admisión, paso y extracción y el modelo de cada una.",
         "RedAire_DwSetup"),
    Step("equipo", "Coloca el extractor de cada vivienda",
         "Clic donde va el extractor individual (falso techo del baño o de la cocina, o en cubierta): es el origen "
         "de la red de extracción de la vivienda.", "RedAire_Source"),
    Step("conducto", "Dibuja el conducto de extracción",
         "Desde la boca del extractor hasta los locales húmedos. Medidas y piezas salen solas.", "RedAire_Route"),
    Step("ramales", "Saca los ramales a cada húmedo",
         "Pincha sobre el conducto: ahí sale la te. Luego los puntos del ramal hasta la cocina, el baño o el aseo.",
         "RedAire_Branch", optional=True),
    Step("terminales", "Pon una boca de extracción en cada húmedo",
         "Pincha dentro de la cocina, el baño o el aseo, a menos de 200 mm del techo y a más de 100 mm de un rincón "
         "(HS 3, 3.1.1): se conecta sola al conducto.", "RedAire_Place"),
    Step("vertical", "Expulsión a cubierta",
         "Origen (el local o la planta) y destino (la cubierta): sube hasta la boca de expulsión, a 3 m de tomas, "
         "ventanas y terrazas (HS 3, 3.2.1).", "RedAire_RoofRiser", optional=True),
    Step("calcular", "Reparte el caudal y calcula",
         "Pone en cada boca el caudal de su módulo autorregulable y calcula la red.", "RedAire_DwDistribute"),
    Step("revisar", "Comprobar HS 3 de las viviendas",
         "Informe por vivienda: tabla 2.1, equilibrio, aberturas (tabla 4.1) con su modelo, bocas dibujadas, "
         "sección de los conductos (4.2.2) y cocina de 50 l/s aparte; CUMPLE / NO CUMPLE / PENDIENTE.",
         "RedAire_DwCheck"),
    Step("informe", "Informe de cálculo de la red",
         "Tramos, piezas, presiones y extractor, con la fuente de cada dato.", "RedAire_Report"),
    Step("bc3", "Mediciones BC3", "Mediciones para Presto por circuito y planta.", "RedAire_ExportBC3"),
    Step("ruido", "Ruido del extractor (opcional)",
         "DB-HR: nivel en los dormitorios y en los vecinos frente al RD 1367/2007.", "RedAire_Noise", optional=True),
    Step("planos", "Plano DXF por planta (opcional)",
         "Los locales salen en su capa con tipo, caudal y modelo de boca o aireador.", "RedAire_Labels",
         optional=True),
    Step("ifc", "Exportar IFC (opcional)", "Cada local va como IfcSpace con sus caudales.", "RedAire_IFC",
         optional=True),
]


# ------------------------------------------------------------------ pasos que faltaban (repaso «Acompaña al técnico»)
# Todo botón de las barras de un ambiente tiene su paso en Pasos (si no lo obliga, opcional).
_BY_KEY = {s.key: s for s in STEPS}
LAMINAS = Step("laminas", "Láminas con cajetín (PDF, opcional)",
               "Una lámina por planta (o por escena guardada): te pregunta cuáles, elige el formato y la escala y "
               "saca PDF y DXF con cajetín, leyenda y flechas del aire.", "RedAire_Sheet", optional=True)
CONJUNTO = Step("conjunto", "Plano conjunto, con la arquitectura en gris (opcional)",
                "Un DXF y un PDF por planta: el plano de arquitectura en gris y encima lo de RedAire y RedAgua, cada sistema en su "
                "color y con leyenda. Te pregunta plantas, sistemas, colores, gris y escala.", "RedAire_Joint", optional=True)
RECUPERADOR = Step("recuperador_equipo", "Recuperador de calor (si lo hay)",
                   "Clic donde va: te pregunta el fabricante y la serie y hacia dónde miran sus bocas; quedan sus "
                   "cuatro bocas (impulsión, retorno, aire exterior y expulsión) para dibujar desde ellas.",
                   "RedAire_Recovery", optional=True)
FANCOIL = Step("fancoil", "Fancoils (si los hay)",
               "Pincha el extremo del conducto donde va cada fancoil (o clic en la planta): es el origen de su red de "
               "impulsión y retorno.", "RedAire_Fancoil", optional=True)


def _insert_after(steps: List[Step], key: str, *new: Step) -> None:
    """Mete ``new`` detrás del paso ``key`` (al final si no está) sin repetir los que ya estén."""
    keys = [s.key for s in steps]
    i = keys.index(key) + 1 if key in keys else len(steps)
    for k, s in enumerate([s for s in new if s.key not in keys]):
        steps.insert(i + k, s)


_insert_after(STEPS, "planos", LAMINAS)
_insert_after(STEPS_GARAJE, "planos", LAMINAS)
_insert_after(STEPS_ZONAS, "locales_datos", _BY_KEY["estructura"])
_insert_after(STEPS_ZONAS, "planos", LAMINAS)
_insert_after(STEPS_CLIMA, "equipo", RECUPERADOR, FANCOIL)
#: Juancar (oficinas, 2026-12-20): caudal por local según ocupación e IDA, y el flexible a la vista
_insert_after(STEPS_CLIMA, "plantas", Step(
    "locales_clima", "Dibuja los locales climatizados",
    "Pincha las esquinas de cada local (o I y un clic dentro) y elige su zona de ocupación (CTE DB-SI): sale el "
    "aire exterior del RITE según el IDA del uso. Si tienes las personas o el caudal por carga térmica, "
    "escríbelos.", "RedAire_ClimaLocal"))
_insert_after(STEPS_CLIMA, "terminales", Step(
    "flexible", "Flexible a los difusores",
    "Viene puesto en climatización: cada difusor se conecta con flexible (máx. 1,5 m, RITE IT 1.3.4.2.10.3) desde "
    "el zapato del conducto. Pulsa para quitarlo o ponerlo en una red.", "RedAire_Flex", optional=True), Step(
    "caudal_locales", "Caudal de cada local en sus difusores",
    "Reparte el caudal de cada local a partes iguales en sus difusores y recalcula. Se hace solo al cerrar un "
    "local; púlsalo si mueves o añades difusores.", "RedAire_ClimaReparto"))
_insert_after(STEPS_CLIMA, "planos", LAMINAS)
#: gimnasio (Juancar, 2026-12-29): como climatización, con el tipo de cada sala, las reglas de trazado y su comprobación
_GYM_HELP = {
    "locales_clima": ("Dibuja las salas del gimnasio",
                      "Pincha las esquinas de cada sala (o I y un clic dentro) y elige su tipo: cardio, musculación, clases, "
                      "vestuario, aseo… De él salen el aire exterior por CO2 y la extracción de los locales de servicio."),
    "recuperador_equipo": ("Recuperador de calor de cada zona",
                           "Clic donde va. Elige la serie y la versión de bocas (LH o RH en S&P) que haga cruzarse menos los "
                           "conductos: es la que se pide al fabricante."),
    "conducto": ("Dibuja los conductos, pegados a la pared",
                 "Ventilación: impulsión por una pared y retorno por la de enfrente, desde las bocas del recuperador. Clima: "
                 "por el centro de la sala. Crúzalos las menos veces posible."),
    "terminales": ("Pon rejillas hacia dentro y difusores centrados",
                   "Rejillas de ventilación en el lado del conducto que mira a la sala, o debajo; difusores de clima en el "
                   "centro. Sin registro junto a una rejilla: se quita la rejilla para inspeccionar."),
}
STEPS_GIMNASIO: List[Step] = [Step(s.key, *_GYM_HELP[s.key], s.command, s.optional) if s.key in _GYM_HELP else s
                              for s in STEPS_CLIMA]
_insert_after(STEPS_GIMNASIO, "locales_clima", Step(
    "gimnasio_datos", "Datos del gimnasio",
    "Todas las salas en un cuadro: tipo, personas a la vez, carga térmica y aire que pasa de una a otra. Y el municipio, "
    "con la distancia de cada expulsión a las ventanas (vuelve aquí cuando las hayas dibujado).", "RedAire_GymSetup"))
STEPS_GIMNASIO.insert(next(i for i, s in enumerate(STEPS_GIMNASIO) if s.key == "locales_clima"), Step(
    "locales_plano", "Saca los locales del plano",
    "Lee el plano de la planta y propone todas las salas, también las abiertas entre sí, con sus ventanas, vigas y cerchas. "
    "Pon nombre a las que quieras y escribe la altura libre y la altura bajo vigas. Si alguna no sale, dibújala en el paso "
    "siguiente.", "RedAire_ArqLocales", optional=True))
_insert_after(STEPS_GIMNASIO, "gimnasio_datos", Step(
    "trazar_local", "Traza cada local diciendo por dónde va",
    "Elige el local, la pared de impulsión, la de retorno y la máquina: salen los conductos por el perímetro, con sus "
    "rejillas. Si lo haces así, los pasos de dibujar conductos y poner rejillas ya están.", "RedAire_TrazarLocal", optional=True))
_insert_after(STEPS_GIMNASIO, "calcular", Step(
    "gimnasio_comprobar", "Comprueba el gimnasio",
    "Informe por sala (aire exterior, equilibrio, trazado) y del conjunto (cruces, bocas del recuperador, codos que no se "
    "pueden fabricar, salidas a la calle).", "RedAire_GymCheck"))
_insert_after(STEPS_VENT, "viviendas_datos", _BY_KEY["estructura"])
_insert_after(STEPS_VENT, "equipo", RECUPERADOR)
_insert_after(STEPS_VENT, "vertical", _BY_KEY["sectorizacion"], _BY_KEY["compuerta_iman"])
_insert_after(STEPS_VENT, "planos", LAMINAS)

SECTORES = Step("sectores", "Sectores de incendio posibles (opcional)",
                "Propongo sobre el plano los sectores, los locales de riesgo especial, las escaleras y los vestíbulos, con su EI "
                "(CTE DB-SI SI 1). Me dices el uso del edificio, qué son los cuartos sin rótulo y qué hay tras las puertas que no "
                "reconozco. Lo valida el proyecto; sus paredes cuentan luego en el paso de sectorización.",
                "RedAire_FireSectors", optional=True)
for _s in (STEPS, STEPS_GARAJE):         # los ambientes con el botón en su barra; en los demás, en el menú
    _s.insert(next(i for i, s in enumerate(_s) if s.key == "sectorizacion"), SECTORES)


#: pasos del as-built de garaje (ambiente «asbuilt_garaje»): la red de un proyecto ya hecho, sacada de su DWG, para
#: medir materiales, calcularla tal cual está y modificarla
STEPS_ASBUILT: List[Step] = [
    Step("plantas", "Plantas y su DWG",
         "El asistente pregunta cuántos sótanos hay y la cota de cada uno, y su plano (DWG, DXF o PDF): cada uno "
         "queda a su cota.", "RedAire_Floors"),
    Step("datos", "Datos del garaje",
         "Plazas, superficie útil, altura libre y si hay control de humo de cada planta, en un solo cuadro: con "
         "ellos se comprueba la normativa.", "RedAire_GarageSetup"),
    Step("plazas", "Cuenta las plazas",
         "Busco las plazas en el plano y te propongo el número de cada planta.", "RedAire_CountParking",
         optional=True),
    Step("zona", "Marca la zona de garaje",
         "Pincha dentro del garaje (o sus esquinas): da la superficie útil y limita las zonas y el CFD.",
         "RedAire_GarageArea", optional=True),
    Step("asbuilt_capas", "Capas de la instalación",
         "Te propongo qué capas son conductos de extracción, de impulsión, etiquetas (medidas y caudales) y "
         "rejillas; lo corriges y aceptas. Si el plano trae varias copias de la planta, eliges la de la instalación "
         "con dos clics. Y la altura del eje de los conductos.", "RedAire_AsBuiltLayers"),
    Step("asbuilt_red", "Reconstruye conductos y rejillas",
         "Saco del plano cada tramo con su medida (bloqueada, como en obra) y cada rejilla con su caudal, y los "
         "dibujo como red de RedAire a la cota de su planta. Lo que no se puede leer, te lo digo: no supongo nada.",
         "RedAire_AsBuiltBuild"),
    Step("equipo", "Coloca el extractor (y el impulsor) que hay",
         "Clic en la punta de la red donde está el ventilador de obra: es el origen para calcular.",
         "RedAire_GarageExtractor"),
    Step("calcular", "Calcula la red tal cual está",
         "Con las medidas del plano y los caudales de las rejillas: velocidades, pérdidas y presión del ventilador.",
         "RedAire_Calculate"),
    Step("avisos", "Revisa los avisos del cálculo",
         "Lo que no cumple sale en rojo; «Consultar» dice por qué. Para un modificado, cambia conductos o rejillas "
         "con los botones de Editar y vuelve a calcular.", "RedAire_Warnings", optional=True),
    Step("revisar", "Comprueba la normativa",
         "Informe por planta: CUMPLE / NO CUMPLE / PENDIENTE (HS 3 y SI 3 y, si aplica, la ordenanza), con la red "
         "tal cual está.", "RedAire_GarageCheck"),
    Step("zonas", "Zonas de extracción (Voronoi)",
         "La zona de cada rejilla: verde si ≤ 100 m² (HS 3).", "RedAire_GarageZones", optional=True),
    Step("cfd", "Barrido del aire (CFD)",
         "Comprueba que las rejillas que hay barren la planta (zonas a menos de 0,10 m/s en rojo).",
         "RedAire_GarageCFD", optional=True),
    Step("asbuilt_medicion", "Medición de chapa y rejillas",
         "m² de chapa (UNE 100716), metros de conducto circular (UNE 100717) y rejillas por medida, por planta y "
         "en total; se puede guardar en CSV.", "RedAire_AsBuiltMeasure"),
    Step("informe", "Informe de cálculo", "Informe de la red calculada.", "RedAire_Report", optional=True),
    Step("bc3", "Mediciones BC3", "Mediciones para Presto por circuito y planta.", "RedAire_ExportBC3",
         optional=True),
    Step("ifc", "Exportar IFC (opcional)", "Modelo BIM de la red as-built.", "RedAire_IFC", optional=True),
]


#: con dos plantas o más: cuadrar sus planos antes de dibujar nada encima (en todos los ambientes)
ALINEAR = Step(
    "alinear", "Alinea las plantas entre sí",
    "Con dos planos o más: busco los pilares que se repiten, compruebo con ascensores y escaleras, y te enseño las "
    "plantas superpuestas con el error en milímetros para que lo confirmes. Hazlo antes de dibujar: lo dibujado no se "
    "mueve con el plano.", "RedAire_AlignFloors", optional=True)
for _s in (STEPS, STEPS_GARAJE, STEPS_ZONAS, STEPS_CLIMA, STEPS_VENT, STEPS_GIMNASIO, STEPS_ASBUILT):
    _insert_after(_s, "plantas" if any(x.key == "plantas" for x in _s) else "datos", ALINEAR)
for _s in (STEPS, STEPS_GARAJE, STEPS_ZONAS, STEPS_CLIMA, STEPS_GIMNASIO, STEPS_VENT):
    _insert_after(_s, "laminas", CONJUNTO)
_insert_after(STEPS_ASBUILT, "bc3", CONJUNTO)


def steps_for(ambiente: str = "") -> List[Step]:
    """Pasos del modo guiado según el ambiente del proyecto ("" = red de aire general)."""
    if ambiente == "asbuilt_garaje":
        return STEPS_ASBUILT
    if ambiente == "garaje":
        return STEPS_GARAJE
    if ambiente == "zonas_comunes":
        return STEPS_ZONAS
    if ambiente == "clima_gimnasio":
        return STEPS_GIMNASIO
    if ambiente.startswith("clima_"):
        return STEPS_CLIMA
    if ambiente == "ventilacion_viviendas":
        return STEPS_VENT
    return STEPS


def done_steps(state: Dict) -> Dict[str, bool]:
    """Qué pasos están hechos según el modelo.

    ``state``: ``equipos`` (ventiladores, UTA, fancoils, recuperadores), ``lineas`` (tramos de eje),
    ``tes`` (ramales que salen de un tramo), ``terminales`` (rejillas y difusores) y ``calculada``
    (hay resultados de cálculo al día). Garaje, además: ``garaje_datos`` (plantas con plazas, superficie
    y altura), ``silenciadores``, ``accesorios``, ``co_detectores``, ``co_central``, ``cuadro_mando``,
    ``cuadro_bomberos`` y las marcas ``comprobado``, ``informe`` y ``bc3`` (botón ya pulsado).
    """
    eq = state.get("equipos", 0) > 0
    ln = state.get("lineas", 0) > 0
    te = state.get("tes", 0) > 0
    tm = state.get("terminales", 0) > 0
    calc = bool(state.get("calculada")) and ln and state.get("repartido", True)   # garaje: tras «Repartir»
    adm = state.get("admision", 0) > 0          # garaje: rejillas naturales o impulsor
    if state.get("locales", 0):                 # zonas comunes: solo salas con recuperador o impulsor
        adm = adm or not state.get("locales_aporte", 0)
    n = lambda k: state.get(k, 0) > 0  # noqa: E731
    if state.get("todos_naturales"):              # zonas comunes sin extractor: no hay red que dibujar
        eq = ln = tm = calc = True
    garaje_nat = bool(state.get("garaje_natural"))    # garaje con ventilación natural (HS 3 3.1.4.1)
    if garaje_nat:
        eq = ln = tm = calc = True
    out = {"equipo": eq, "conducto": ln, "ramales": te, "terminales": tm, "admision": adm,
            "calcular": calc, "vertical": n("verticales"), "recuperador": (n("recuperadores") or not n("locales_rec"))
            and state.get("impulsores_local", 0) >= state.get("locales_par", 0), "revisar": bool(state.get("comprobado")),
            "datos": bool(state.get("garaje_datos")), "silenciador": n("silenciadores"),
            "accesorios": n("accesorios"), "co": n("co_detectores") and n("co_central"),
            "mando": n("cuadro_mando"), "bomberos": n("cuadro_bomberos"),
            "informe": bool(state.get("informe")), "bc3": bool(state.get("bc3")),
            "zonas": bool(state.get("zonas")), "cfd": bool(state.get("cfd")), "zona": n("zonas_garaje"),
            "pendiente": n("pendientes"),
            "estructura": n("estructura"), "montante": n("montantes"), "plantas": n("plantas"),
            "equilibrar": bool(state.get("equilibrar")), "sectorizacion": bool(state.get("sectorizacion")),
            "sectores": n("zonas_incendio"),
            "compuerta_iman": n("cf_mano"), "sala": n("salas_ventiladores"), "conducto_ei": n("conductos_ei"),
            "interferencias": bool(state.get("interferencias")), "planos": bool(state.get("planos")),
            "ifc": bool(state.get("ifc")), "ruido": n("ruido"), "simular": bool(state.get("simular")),
            "termico": bool(state.get("termico")), "locales": n("locales"),
            "viviendas": n("locales_vivienda"), "viviendas_datos": bool(state.get("viviendas_datos")),
            "locales_datos": bool(state.get("locales_datos")),
            "alinear": bool(state.get("plantas_alineadas")),
            "reconocer": bool(state.get("plano_reconocido")), "plazas": bool(state.get("plazas_contadas")),
            "locales_plano": n("locales_vivienda") or n("locales_del_plano"), "trazar_local": n("trazados"),
            "impulsor": n("impulsores"), "fancoil": n("fancoils"),
            "recuperador_equipo": n("recuperadores"), "laminas": bool(state.get("laminas")), "conjunto": bool(state.get("conjunto")),
            "salida": state.get("salidas", 0) >= state.get("extractores", 0),
            "asbuilt_capas": bool(state.get("asbuilt_capas")), "asbuilt_red": n("asbuilt_lineas"),
            "asbuilt_medicion": bool(state.get("asbuilt_medicion")),
            "avisos": bool(state.get("avisos_vistos")),
            "gimnasio_datos": bool(state.get("gimnasio_datos")), "gimnasio_comprobar": bool(state.get("comprobado")),
            "locales_clima": n("locales_clima"), "flexible": n("redes") and state.get("redes_flex", 0) >= state.get(
                "redes", 0), "caudal_locales": bool(state.get("caudal_locales")) or not n("locales_clima")}
    if garaje_nat:                                    # sin extractores: ni CO, ni cuadro de mando, ni salida
        out.update(co=True, mando=True, salida=True)
    return out


def next_step(state: Dict, ambiente: str = "") -> Step:
    """Primer paso obligatorio sin hacer (los opcionales, como los ramales, no bloquean)."""
    done = done_steps(state)
    steps = steps_for(ambiente)
    for s in steps:
        if not s.optional and not done[s.key]:
            return s
    return steps[-1]


def chained(prev_key: str, state: Dict, ambiente: str = "") -> "Step | None":
    """Encadenar pasos: si el paso que tocaba (``prev_key``) acaba de quedar hecho, el siguiente que toca, para
    lanzar su herramienta sin volver al panel. None si no se ha terminado nada (abrir un documento, cambiar de
    ambiente o deshacer no lanzan nada) o si ya no queda ningún paso obligatorio."""
    if not prev_key:
        return None
    done = done_steps(state)
    if not done.get(prev_key):
        return None
    nxt = next_step(state, ambiente)
    if nxt.key == prev_key or done.get(nxt.key):
        return None
    return nxt


# ------------------------------------------------------------------ trazado
MODES = ("conducto", "ramal")

#: sobre qué está el ratón → qué pasará al pinchar
HOVER = {
    "boca": "boca del equipo: el conducto sale de aquí",
    "extremo": "final de un conducto: sigue desde aquí",
    "en tramo": "sobre un conducto: aquí saldrá una te",
    "eje X": "alineado con el eje X",
    "eje Y": "alineado con el eje Y",
    "eje de la boca": "en el eje de la boca del equipo",
    "libre": "punto libre",
}

KEYS = ("Teclas: X / Y fijan el eje · A automático · U / D montante arriba / abajo · "
        "Retroceso deshace · Enter o Esc termina")


def starts_branch(kind: str) -> bool:
    """Un ramal solo puede empezar sobre un conducto (tramo o extremo) o en la boca de un equipo."""
    return kind in ("en tramo", "extremo", "boca")


def route_hint(mode: str, n_points: int, hover: Optional[str] = None) -> str:
    """Frase grande con lo que hay que hacer ahora en Dibujar conducto / Sacar ramal.

    ``n_points``: puntos ya pinchados; ``hover``: tipo de enganche bajo el ratón (``Snap.kind``).
    """
    if n_points == 0:
        if mode == "ramal":
            txt = "1 · Pincha SOBRE un conducto donde sale el ramal (ahí se pone la te)."
            if hover and not starts_branch(hover):
                txt += " Acércate a un conducto: aquí no hay ninguno."
        else:
            txt = ("1 · Pincha el ORIGEN: la boca del ventilador, el final de un conducto "
                   "o un punto libre.")
    elif n_points == 1:
        txt = ("2 · Pincha el SIGUIENTE punto, o teclea la longitud en mm y Enter "
               "(va hacia donde apunta el ratón).")
    else:
        txt = ("3 · Sigue pinchando puntos (los codos salen solos). Para TERMINAR: "
               "Enter, Esc o Aceptar, y se calcula.")
    if hover and hover in HOVER and not (mode == "ramal" and n_points == 0 and not starts_branch(hover)):
        txt += f"\nRatón: {HOVER[hover]}."
    return txt


def after_route(state: Dict) -> str:
    """Mensaje al terminar un trazado: qué hacer después."""
    s = next_step(state)
    if s.key in ("calcular", "revisar"):
        return "Red calculada. Siguiente: revisa los avisos (R, W) y saca el informe."
    return f"Siguiente paso: {s.title.lower()}."


# ------------------------------------------------------------------ colocar terminales
PLACE_KEYS = "Teclas: Retroceso deshace el último · Enter o Esc termina y calcula"
MAGNET_KEYS = ("Teclas: R gira la rejilla · T cambia la cara (abajo / arriba) · Retroceso deshace la última · "
               "Enter o Esc termina y calcula")


def place_hint(n_placed: int, dist_mm=None, has_ducts: bool = True) -> str:
    """Frase grande de *Colocar y conectar*: qué hacer ahora y qué pasará al pinchar.

    ``dist_mm``: distancia en planta del ratón al conducto al que se conectaría (None = ratón fuera
    de la vista o sin conducto), o ``("punta", mm)`` si se conectaría en la punta libre del conducto."""
    if not has_ducts:
        return ("No hay conductos de este circuito: dibuja antes el conducto (o cambia el circuito "
                "arriba). Si pinchas, el terminal queda suelto, sin conectar.")
    if n_placed == 0:
        txt = ("1 · Elige arriba tipo, modelo y caudal.\n2 · Pincha en la planta donde va el difusor "
               "o la rejilla: se conecta solo al conducto más cercano.")
    else:
        txt = ("Sigue pinchando donde va cada terminal. Para TERMINAR: botón «Terminar y calcular la "
               "red», Enter o Esc.")
    if isinstance(dist_mm, tuple):
        txt += (f"\nRatón: se conectará en la PUNTA del conducto, a {dist_mm[1] / 1000:.2f} m (el conducto "
                "sigue hasta la rejilla, sin te ni tramo en fondo de saco).")
    elif dist_mm is not None:
        txt += f"\nRatón: se conectará al conducto a {dist_mm / 1000:.2f} m (te, ramal y bajada)."
    return txt


def damper_hint(n_placed: int, status: Optional[str] = None, reason: str = "", model: str = "",
                has_ducts: bool = True) -> str:
    """Frase grande de *Compuerta cortafuegos (imán)* según el color de la compuerta bajo el ratón."""
    if not has_ducts:
        return "No hay conductos calculados: dibuja antes el conducto. La compuerta se pega a un conducto."
    if status is None:
        if n_placed == 0:
            return ("1 · Acerca el ratón a un conducto: la compuerta se pega a su eje y, si cerca hay un muro o "
                    "forjado de sector, salta al paso.\n2 · Verde: clic para ponerla. Ámbar: elige arriba la EI. "
                    "Rojo: aquí no.")
        return ("Acerca el ratón a otro conducto para la siguiente compuerta, o TERMINA con el botón «Terminar y "
                "calcular la red», Enter o Esc.")
    if status == "ok":
        return f"VERDE · {reason}. Clic para poner la {model}."
    if status == "aviso":
        return f"ÁMBAR · Se puede poner: {reason}. Clic para poner la {model}."
    return f"ROJO · Aquí no: {reason}. Muévela por el conducto."


def magnet_hint(n_placed: int, status: Optional[str] = None, face: str = "", reasons=(),
                has_ducts: bool = True) -> str:
    """Frase grande de *Rejillas con imán* según el color de la rejilla bajo el ratón.

    ``status``: ``ok`` (verde), ``aviso`` (ámbar), ``mal`` (rojo) o None (lejos de un conducto)."""
    if not has_ducts:
        return "No hay conductos: dibuja antes el conducto. Las rejillas se pegan a un conducto."
    why = "; ".join(reasons)
    if status is None:
        if n_placed == 0:
            return ("1 · Elige arriba modelo y caudal.\n2 · Acerca el ratón a un conducto: la rejilla "
                    "se pega a la cara más cercana y se pinta verde, ámbar o roja.")
        return ("Acerca el ratón a otro punto del conducto para la siguiente rejilla, o TERMINA con el "
                "botón «Terminar y calcular la red», Enter o Esc.")
    if status == "ok":
        return f"VERDE · Clic para ponerla ({face}). Desliza por el conducto para moverla."
    if status == "aviso":
        return f"ÁMBAR · Se puede poner, con aviso: {why}. Clic para ponerla o muévela un poco."
    return (f"ROJO · Aquí no cabe: {why}. Muévela por el conducto, gírala con R o prueba otra cara "
            "(T o acercándote a otro lado).")
