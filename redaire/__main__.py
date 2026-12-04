# SPDX-License-Identifier: GPL-3.0-or-later
"""CLI: python -m redaire red.json [--csv salida.csv] [--bc3 salida.bc3] [--config config.json]"""
import argparse
import os
import sys

from .core import load_config, solve
from .core.io_json import load_network
from .core.report import text_report, write_csv


def main(argv=None):
    """CLI: `python -m redaire red.json [--csv salida.csv]` calcula una red JSON e imprime el informe."""
    p = argparse.ArgumentParser(prog="redaire", description="Cálculo de redes de conductos")
    p.add_argument("red", help="red en JSON")
    p.add_argument("--csv", help="exportar resultados a CSV (separador ;)")
    p.add_argument("--bc3", help="exportar mediciones a BC3 (FIEBDC-3) para Presto")
    p.add_argument("--config", help="JSON con medidas, coeficientes y chapa propios")
    a = p.parse_args(argv)
    net = load_network(a.red)
    cfg = load_config(a.config)
    res = solve(net, cfg)
    print(text_report(res))
    if a.csv:
        write_csv(res, a.csv)
        print(f"\nCSV guardado en {a.csv}")
    if a.bc3:
        from .core.bc3 import write_bc3
        from .core.tarifa import from_config
        n = write_bc3(res, a.bc3, os.path.splitext(os.path.basename(a.red))[0], net.settings,
                      tarifa=from_config(cfg))
        print(f"BC3 guardado en {a.bc3} ({n} partidas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
