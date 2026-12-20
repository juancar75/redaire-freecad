# redaire-dwg2dxf

Conversor de DWG a DXF de RedAire, en Rust. Lee el DWG (R13/R14 a 2018 y posteriores) con la librería
[acadrust](https://crates.io/crates/acadrust) y escribe un DXF que lee `redaire/core/dxf.py`.

    redaire-dwg2dxf ENTRADA.dwg SALIDA.dxf
    redaire-dwg2dxf ENTRADA.dxf SALIDA.dwg      (solo para crear DWG de prueba)
    redaire-dwg2dxf --version

Compilar: `cargo build --release` (sale en `target/release/`). La CI (`.github/workflows/conversor-dwg.yml`) lo
compila para Windows, Linux y macOS y lo publica en la pre-release `conversor-dwg-<versión>`, de donde RedAire lo
descarga con un clic (`redaire/core/dwg.py`). Al cambiar la versión de `Cargo.toml`, cambia también
`OWN_VERSION` en `redaire/core/dwg.py` (lo comprueba una prueba).

Licencias: este programa, GPL-3.0-or-later como RedAire. acadrust es MPL-2.0 (su código fuente está en crates.io);
sus dependencias, MIT o Apache-2.0 (`cargo tree` las lista). La MPL-2.0 permite enlazarla en un programa GPL.
