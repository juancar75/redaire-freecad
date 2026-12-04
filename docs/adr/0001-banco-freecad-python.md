# ADR-0001: Banco de trabajo de FreeCAD en Python, motor sin FreeCAD

- Estado: Aceptado
- Fecha: 2026-11-22

## Contexto

Se quiere un programa tipo EasyDuct (S&P/CYPE) libre, con dibujo en planta y 3D, que pueda
crecer hacia BIM. Se valoraron IngeTrazo, CYPE, TeKton3D y desarrollos propios.

## Decisión

Banco de trabajo (*workbench*) de **FreeCAD 1.x** escrito en Python. El cálculo vive en
`redaire/core`, Python puro sin FreeCAD ni Qt; `redaire/gui` solo traduce entre el documento
de FreeCAD y el motor.

## Alternativas consideradas

- Programa propio con su ventana de dibujo: mucho más trabajo (CAD, 3D, ficheros) sin ventaja.
- Plugin de AutoCAD/GstarCAD: licencias de pago y API cerrada.

## Consecuencias

- FreeCAD aporta dibujo (Draft), 3D, ficheros `.FCStd` e IFC (BIM).
- El motor se prueba en milisegundos con `pytest` y se puede usar por línea de comandos.
- La interfaz solo se prueba de verdad dentro de FreeCAD: los tests de GUI usan un FreeCAD simulado.
