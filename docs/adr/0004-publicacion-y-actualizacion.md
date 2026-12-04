# ADR-0004: Publicación por main + instalador en releases

- Estado: Aceptado
- Fecha: 2026-11-22

## Contexto

El equipo no domina git. Hace falta instalar con un clic y actualizar desde FreeCAD.

## Decisión

- **Versión publicada** = `<version>` de `package.xml` en la rama `main` (mismo número en
  `redaire/__init__.py`, notas en `CHANGELOG.md`).
- *Buscar actualizaciones* lee esa versión por la API de GitHub, primero sin token (el
  repositorio es público desde 2026-12-04, como presupuestos-bc3) y, si GitHub lo niega, con
  un token de solo lectura guardado; descarga el zip de `main`, guarda copia y sustituye la instalación.
  No toca instalaciones hechas con `git clone`.
- La acción *Instalador Windows* compila `Instalar_RedAire.exe` (PyInstaller) y crea la
  release `vX.Y.Z` cada vez que cambia `package.xml`.

## Alternativas consideradas

- Gestor de complementos de FreeCAD: exige repositorio público o configuración manual.

## Consecuencias

- Publicar = subir versión + push. Un push a `main` sin subir versión no llega a los usuarios.
