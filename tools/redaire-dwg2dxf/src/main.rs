// SPDX-License-Identifier: GPL-3.0-or-later
//! Conversor de RedAire: DWG → DXF (y DXF → DWG, para las pruebas) con acadrust, sin programas externos.
//!
//!     redaire-dwg2dxf ENTRADA.dwg SALIDA.dxf
//!     redaire-dwg2dxf ENTRADA.dxf SALIDA.dwg      (solo para crear DWG de prueba)
//!     redaire-dwg2dxf --version
//!
//! Sale con 0 si todo fue bien; si no, explica el fallo en español por la salida de errores (la lee
//! redaire/core/dwg.py y se la enseña al técnico) y sale con 1 (argumentos), 2 (leer) o 3 (escribir).
use acadrust::{DwgReader, DwgWriter, DxfReader, DxfWriter};
use std::path::Path;
use std::process::exit;

fn ext(p: &str) -> String {
    Path::new(p).extension().map(|e| e.to_string_lossy().to_lowercase()).unwrap_or_default()
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.first().map(String::as_str) == Some("--version") {
        println!("redaire-dwg2dxf {} (acadrust 0.6.9)", env!("CARGO_PKG_VERSION"));
        return;
    }
    if args.len() != 2 {
        eprintln!("uso: redaire-dwg2dxf ENTRADA.dwg SALIDA.dxf");
        exit(1);
    }
    let (src, dst) = (&args[0], &args[1]);
    let doc = if ext(src) == "dxf" {
        DxfReader::from_file(src).and_then(|mut r| r.read())
    } else {
        DwgReader::from_file(src).and_then(|mut r| r.read())
    };
    let doc = match doc {
        Ok(d) => d,
        Err(e) => {
            eprintln!("no se pudo leer «{src}»: {e}");
            exit(2);
        }
    };
    let res = if ext(dst) == "dwg" {
        DwgWriter::write_to_file(dst, &doc)
    } else {
        DxfWriter::new(&doc).write_to_file(dst)
    };
    if let Err(e) = res {
        eprintln!("no se pudo escribir «{dst}»: {e}");
        exit(3);
    }
}
