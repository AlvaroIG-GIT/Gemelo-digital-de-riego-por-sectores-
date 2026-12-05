"""Copia de seguridad y restauración del histórico (REQ-35).

    python -m gemelo.mantenimiento copia [--origen RUTA] [--destino RUTA]
    python -m gemelo.mantenimiento restaurar COPIA [--destino RUTA]
    python -m gemelo.mantenimiento verificar RUTA

La copia se hace con la API de copia de SQLite, que es segura aunque el panel esté escribiendo.
Para restaurar hay que parar antes el panel.
"""
from __future__ import annotations
import argparse
import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
BD_DEFECTO = RAIZ / "salidas_ejecucion" / "historico.sqlite"
TABLAS = ("datos_brutos", "resultados")


def verificar(ruta) -> dict:
    """Comprueba que el fichero es un histórico SQLite íntegro y devuelve sus recuentos."""
    ruta = Path(ruta)
    if not ruta.is_file():
        raise ValueError(f"No existe el fichero {ruta}")
    try:
        con = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
        try:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("la base de datos está dañada")
            existentes = {f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not set(TABLAS) <= existentes:
                raise ValueError("no parece un histórico del gemelo: faltan las tablas " + ", ".join(sorted(set(TABLAS) - existentes)))
            return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLAS}
        finally:
            con.close()
    except sqlite3.DatabaseError as e:
        raise ValueError(f"no es una base de datos SQLite válida: {e}") from e


def copia(origen=BD_DEFECTO, destino=None) -> Path:
    origen = Path(origen)
    if not origen.is_file():
        raise ValueError(f"No existe el histórico {origen}")
    destino = Path(destino) if destino else RAIZ / "copias" / f"historico_{datetime.now():%Y%m%d_%H%M%S}.sqlite"
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        raise ValueError(f"Ya existe {destino}; no se sobrescribe una copia")
    src = sqlite3.connect(str(origen))
    dst = sqlite3.connect(str(destino))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    verificar(destino)
    return destino


def restaurar(copia_ruta, destino=BD_DEFECTO) -> dict:
    """Sustituye el histórico por la copia. Antes guarda el actual con la terminación .antes_de_restaurar."""
    copia_ruta, destino = Path(copia_ruta), Path(destino)
    verificar(copia_ruta)                                          # no se toca nada si la copia no es válida
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        previa = destino.with_name(destino.name + ".antes_de_restaurar")
        shutil.copy2(destino, previa)
    for sufijo in ("-wal", "-shm"):
        Path(str(destino) + sufijo).unlink(missing_ok=True)
    temporal = destino.with_name(destino.name + ".tmp")
    src, dst = sqlite3.connect(str(copia_ruta)), sqlite3.connect(str(temporal))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    os.replace(temporal, destino)
    return verificar(destino)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    c = sub.add_parser("copia")
    c.add_argument("--origen", default=str(BD_DEFECTO))
    c.add_argument("--destino")
    r = sub.add_parser("restaurar")
    r.add_argument("copia")
    r.add_argument("--destino", default=str(BD_DEFECTO))
    v = sub.add_parser("verificar")
    v.add_argument("ruta")
    a = ap.parse_args(argv)
    try:
        if a.orden == "copia":
            ruta = copia(a.origen, a.destino)
            print(f"Copia guardada en {ruta}  {verificar(ruta)}")
        elif a.orden == "restaurar":
            print(f"Histórico restaurado desde {a.copia}  {restaurar(a.copia, a.destino)}")
        else:
            print(f"Histórico correcto  {verificar(a.ruta)}")
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
