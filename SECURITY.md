# Política de seguridad

Mientras el proyecto esté en 0.x solo recibe correcciones la última versión publicada.

## Cómo informar

**No abras una Issue pública.** Usa *Security → Report a vulnerability* en este repositorio con
la versión, los pasos para reproducirlo (datos sintéticos) y el impacto.

## Ámbitos sensibles

- **Actualizador e instalador**: descargan y sustituyen código. Cualquier vía para instalar
  algo que no venga de este repositorio es una vulnerabilidad.
- **Token de GitHub**: se guarda en las preferencias de FreeCAD; debe ser de solo lectura y
  solo de este repositorio. Nunca se escribe en ficheros del proyecto ni en registros.
- **Integridad del cálculo**: un resultado que se presente como VALIDADO sin serlo se trata
  como fallo grave.
