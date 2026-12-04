# ADR-0007: Integración BIM (IFC)

- Estado: Aceptado (pasos 1 y 2 hechos)
- Fecha: 2026-11-22

## Contexto

La red debe entrar en un flujo BIM: verse y coordinarse con arquitectura y estructura en
otros programas (Revit, Navisworks, BIMcollab...) y llevar sus datos (caudal, medida,
pérdida, sistema).

## Decisión propuesta

1. Generar, a partir del resultado, **objetos BIM de FreeCAD** (`Arch.makeComponent`) con
   `IfcType`: *Duct Segment* por tramo, *Duct Fitting* por pieza, *Air Terminal* por rejilla,
   *Fan* / *Unitary Equipment* por la UTA, agrupados en un *IfcDistributionSystem* por red.
2. Propiedades IFC en conjuntos *Pset_DuctSegmentTypeCommon* y uno propio *RedAire_Calculo*
   (caudal, velocidad, ΔP, espesor, fuente).
3. Exportar con el exportador IFC del banco BIM de FreeCAD (IFC4), sin escribir IFC a mano.
4. Importar arquitectura IFC como referencia para dibujar la ruta encima.

## Alternativas consideradas

- Escribir IFC directamente con IfcOpenShell: más control, pero duplica lo que ya hace FreeCAD.

## Avance

- 2026-11-22 (0.8.0): paso 1 hecho — piezas 3D (codos, reducciones, derivaciones) validadas con
  FreeCAD real en la CI.
- 2026-11-22 (0.9.0): paso 2 hecho — componentes BIM con IfcType y Pset RedAire_Calculo; exportación
  IFC4 con IfcDistributionSystem por circuito y PredefinedType (retoque con IfcOpenShell, porque
  FreeCAD no exporta grupos como sistemas). Validado con FreeCAD real e `ifcopenshell.validate`.
- 2026-11-22 (0.10.0): puertos IfcDistributionPort en cada boca y conexiones IfcRelConnectsPorts;
  la te pasa a ser pieza propia (IfcDuctFitting JUNCTION) para poder conectar los ramales.

## Consecuencias

- Requiere las piezas 3D reales (codos, tes, reducciones) para que la geometría IFC sea útil.
- Hay que probarlo en FreeCAD real y abrir el IFC en un visor (p. ej. BIMvision) antes de aceptar.
