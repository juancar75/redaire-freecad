# Requisitos IDS del IFC de RedAire

`redaire.ids` es un fichero **IDS 1.0** (Information Delivery Specification de buildingSMART):
dice qué tiene que llevar el IFC de una red de conductos para darlo por bueno. Sirve para
RedAire y para comprobar el IFC de cualquier otro programa con el mismo criterio.

| Especificación | Se aplica a | Exige |
|---|---|---|
| Tramos de conducto | IfcDuctSegment (al menos 1) | RIGIDSEGMENT/FLEXIBLESEGMENT, nombre, Pset RedAire_Calculo (Seccion, Caudal_m3h, Velocidad_ms, Friccion_Pa_m, DP_friccion_Pa, DP_tramo_Pa, DP_acumulada_Pa, Circuito, Material), Qto_DuctSegmentBaseQuantities (Length, GrossCrossSectionArea), sistema y planta |
| Piezas especiales | IfcDuctFitting | BEND/TRANSITION/JUNCTION, nudo, secciones de entrada y salida, circuito, sistema y planta |
| Rejillas y difusores | IfcAirTerminal (al menos 1) | DIFFUSER/GRILLE/REGISTER/LOUVRE, caudal, ΔP, modelo, Pset_AirTerminalOccurrence.AirFlowRate, sistema y planta |
| Compuertas | IfcDamper | tipo de compuerta, ΔP de catálogo, sección, circuito, sistema y planta |
| Ventiladores | IfcFan | caudal y presión requerida, sistema |
| Circuitos | IfcDistributionSystem (al menos 1) | VENTILATION/EXHAUST, nombre y Pset RedAire_Circuito (Caudal_total_m3h, DP_critico_Pa) |
| Puertos | IfcDistributionPort (al menos 1) | sentido SOURCE/SINK, tipo DUCT, anidado en su elemento |

«Planta» se cumple si la red tiene puesta la propiedad **Planta** (Sótano 1, Planta 1…).

## Cómo comprobar un IFC

- **Programa propio de IfcOpenShell (ifctester)**, el que usa la CI:

  ```
  pip install ifcopenshell ifctester
  python -m ifctester docs/ids/redaire.ids modelo.ifc
  ```

- **Bonsai (Blender)**: pestaña *Quality and Coordination → Quality Control*, cargar el IDS y el IFC.
- **Servicio de validación de buildingSMART** (https://validate.buildingsmart.org, con cuenta
  gratuita): comprueba el esquema y las reglas normativas del IFC. Sube allí el IFC exportado.
- usBIM.IDS, BIMcollab Zoom o Solibri también leen IDS 1.0.

Si cambia lo que exporta RedAire (nuevas clases o propiedades), actualiza este IDS en el mismo
cambio: las pruebas (`tests/test_bim.py`) y la CI con FreeCAD real lo comprueban.
