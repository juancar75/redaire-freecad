# ADR-0003: Nunca un cero silencioso

- Estado: Aceptado
- Fecha: 2026-11-22

## Contexto

Un programa de cálculo que rellena con 0 lo que no sabe da resultados que parecen buenos y no
lo son. El responsable del proyecto exige no inventar datos.

## Decisión

Todo valor que no salga de norma, tabla o catálogo se marca con una palabra clave visible:

| Marca | Significado | Efecto en el estado |
|---|---|---|
| PENDIENTE | La fuente no da dato (casilla vacía, fuera de catálogo) | INCOMPLETO |
| FUERA DE RANGO | Se usó el valor de borde de una tabla | NO VALIDADO |
| EXTRAPOLADO | Catálogo fuera de su rango | NO VALIDADO |
| genérico / VERIFICAR | Coeficiente o valor de partida sin fuente | NO VALIDADO |
| HIPÓTESIS | Lo que la norma no fija y RedAire supone (configurable) | Informativo |

## Consecuencias

- Las tablas muestran PENDIENTE en rojo; el BC3 avisa de partidas pendientes.
- Las pruebas comprueban que lo desconocido queda PENDIENTE (`test_strict_library_leaves_pending_not_zero`).
