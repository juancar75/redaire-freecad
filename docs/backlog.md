# Backlog

> Referencia versionada de lo pendiente. Cada tarea puede abrirse como Issue con la plantilla
> *Tarea de desarrollo* citando su identificador. Prioridad: P0 crítico · P1 alto · P2 normal.

## Validación

| Id | Tarea | Prioridad |
|---|---|---|
| R-001 | Probar en FreeCAD 1.0 y 1.1 reales: geometría 3D, selección, reabrir el `.FCStd`, panel de resultados | P0 |
| R-002 | Probar `Instalar_RedAire.exe` en Windows 10/11 (SmartScreen, carpetas `FreeCAD` y `FreeCAD\v1-1`) | P0 |
| R-003 | Abrir un BC3 de RedAire en Presto 8.8 y revisar capítulos y mediciones | P1 |
| R-004 | Revisar AIRTUB frente a SMACNA 1990 (rejillas 30°/90° de 14-14A y velocidad de referencia) | P1 |
| R-005 | Revisión técnica externa de `docs/reglas-calculo.md` | P1 |

## BIM y planos

| Id | Tarea | Prioridad |
|---|---|---|
| B-001 | ~~Piezas 3D reales: codos, reducciones, derivaciones~~ (hecho en 0.8.0). Falta: codos de gajos dibujados por gajos, injertos con cuello y tes de pantalón | P2 |
| B-002 | ~~Objetos BIM con tipo IFC y exportación IFC4~~ (hecho en 0.9.0). Puertos hechos en 0.10.0. Falta: tipos (IfcDuctSegmentType…) compartidos | P2 |
| B-003 | Importar arquitectura IFC/DXF como referencia para trazar | P2 |
| B-004 | Etiquetas de medida y caudal en el dibujo; planos con TechDraw y DXF | P2 |

## Cálculo y piezas

| Id | Tarea | Prioridad |
|---|---|---|
| C-001 | Elegir tipo de pieza (codo con álabes, entrada 45°, zapato) con su tabla SMACNA | P2 |
| C-002 | Piezas de AIRTUB que faltan: tolva (Idelchik 5.27), injerto, rejillas (SMACNA 8-6/8-7) | P2 |
| C-003 | Ampliaciones (14-11) y tes con compuerta o extractor | P2 |
| C-004 | Rectangular con refuerzo y circular con rigidizadores (hoy solo se avisa) | P2 |
| C-005 | Oval en depresión (3-15M solo cubre presión positiva) | P2 |
| C-006 | Ruido en la red y recuperación estática | P2 |
| C-007 | Aviso si el Ø de conexión del difusor no coincide con el conducto | P2 |
| C-008 | RITE IT 1.2.4.5.2: tabla de eficiencia mínima de recuperación (texto consolidado BOE) | P1 |
| C-009 | Bocas del recuperador en el dibujo (conectar cada red a su boca y medida de conexión) | P2 |

## Medición

| Id | Tarea | Prioridad |
|---|---|---|
| M-001 | UNE 100717: derivación simple/cónica, injertos, tapas, plenum y transformación | P2 |
| M-002 | UNE 100716: transformación, tapas, cuellos de rejilla y desvíos | P2 |
| M-003 | Aislamiento térmico (m²) en el BC3 | P2 |

## Catálogos

| Id | Tarea | Prioridad |
|---|---|---|
| K-001 | Rejilla de puerta (Serie 20.2) | P2 |
| K-002 | Nivel sonoro de la 210-TA (gráfico 3) | P2 |
| K-003 | Compuertas 29-O y Serie 100, TAC-200, 230-SP | P2 |
| K-004 | ~~CVHT y CHGT como ventilador de catálogo~~ (hecho en 0.7.0). Falta: potencia de motor de CVHT (líneas de potencia) y curvas por rpm de CVHT-15/18/20/25 | P2 |
| K-005 | Módulos de batería y atenuación del ECOEVO 3 como pérdidas adicionales de catálogo | P2 |
| K-006 | Confirmar con Luymar que SELECCIÓN es presión disponible y la filtración de extracción | P1 |
