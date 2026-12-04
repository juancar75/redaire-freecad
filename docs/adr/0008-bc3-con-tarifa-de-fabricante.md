# ADR-0008: BC3 valorado con tarifa de fabricante (PVP + descuento como factor)

- Estado: Aceptado (sustituye en parte a [ADR-0005](0005-bc3-sin-precios.md))
- Fecha: 2026-11-25

## Contexto

Juancar pasó la tarifa MetalAir 2026 (conducto circular helicoidal galvanizado y accesorios).
Regla de presupuestos: el material de fabricante va a **PVP de tarifa con su descuento visible
y recalculable**, nunca a neto. Los textos de las partidas los ve el cliente.

## Decisión

- Tablas de la tarifa en `redaire/catalogs/tarifas/<archivo>.json`, extraídas del PDF con
  `tools/extraer_tarifa_metalair.py` y la página de origen. El PDF no se guarda en el repo.
- Sin interpolar: Ø o espesor fuera de tabla = sin precio. Si el espesor de cálculo no está
  tarifado para ese Ø se toma el inmediato superior (aviso en el texto del recurso).
- En el BC3, la partida valorada se descompone (~D) en un **recurso de material (tipo 3) a PVP**
  con el **factor = 1 − descuento**. Presto enseña el factor y lo recalcula si cambia.
- Las notas internas (tarifa, página, descuento, criterio) van en el texto del recurso, no en el
  de la partida.
- Circular UNE 100717: el ml de partida (que ya convierte codos, tes y reducciones en ml) se
  valora a €/ml de tubo. Es **criterio RedAire**: la norma mide, no valora.
- Configuración `"tarifa": {"archivo": "metalair_2026", "descuento_pct": 0}`; archivo vacío =
  BC3 sin precios como antes.

## Consecuencias

- Las partidas circulares se separan también por espesor (cambia el precio).
- Valorado: RA2 circular galvanizado, RA6 compuertas de regulación circulares, abrazadera de
  RA4 (varilla y anclaje no están en la tarifa). Sin precio: rectangular, oval, inox,
  terminales y equipos.
- MetalAir dice en sus condiciones (6º) que sus precios «se aplicarán netos»: por eso el
  descuento por defecto es 0 %; se pone el pactado en la configuración.
