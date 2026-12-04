# ADR-0005: Mediciones BC3 sin precios

- Estado: Sustituido en parte por [ADR-0008](0008-bc3-con-tarifa-de-fabricante.md) (sigue valiendo sin tarifa)
- Fecha: 2026-11-22

## Contexto

Los presupuestos se hacen en Presto 8.8 con tarifas de fabricante a PVP y descuento visible
(nunca a neto). RedAire no tiene tarifas.

## Decisión

El BC3 lleva capítulos, partidas, textos y **mediciones** con precio 0. Se valora en Presto
(o con `presupuestos-bc3`). Formato igual al que exporta Presto 8.8: FIEBDC-3/2002, ANSI,
CRLF, `~K|\2\2\3\2\2\2\2\EUR\|0|`, códigos de 12 caracteres como máximo.

## Consecuencias

- Las partidas se agrupan por lo que cambia el precio: material y espesor (rectangular,
  m²), material y medida (circular, ml), modelo y medida (terminales).
- Verificado con el importador de `presupuestos-bc3`: 0 incidencias y 0 discrepancias.
