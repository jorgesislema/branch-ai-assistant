"""Restaura una copia de seguridad cifrada y compara antes de reemplazar.

Uso:
  python tools/restore.py COPIA.sqlite.enc            (muestra, compara y pide confirmación)
  python tools/restore.py COPIA.sqlite.enc --si       (restaura y reemplaza sin preguntar)
  python tools/restore.py COPIA.sqlite.enc --db OTRA.db --nuevo SALIDA.sqlite

Flujo: verifica el .sha256 del .enc, descifra (un byte cambiado se rechaza),
restaura en un archivo NUEVO, compara conteos por tabla con la base actual y,
solo con confirmación, guarda la actual como .previa y la reemplaza.
"""
import argparse
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from tools.backup import conteos, descifrar, sha256_archivo  # noqa: E402

GUAYAQUIL = ZoneInfo("America/Guayaquil")


def verificar(ruta: Path) -> None:
    """Rechaza la copia si el .sha256 no coincide con el .enc."""
    lado = Path(str(ruta) + ".sha256")
    if not lado.exists():
        raise ValueError("sin archivo .sha256: no se restaura")
    esperado = lado.read_text(encoding="utf-8").strip().split()[0]
    real = sha256_archivo(ruta)
    if esperado != real:
        raise ValueError("respaldo alterado: el sha256 no coincide")


def restaurar(ruta: Path, secreto: str, nuevo: Path) -> dict:
    """Verifica, descifra y restaura en un archivo nuevo. Devuelve conteos."""
    verificar(ruta)
    if not secreto:
        raise ValueError("sin clave: configura BACKUP_KEY o escríbela en consola")
    nuevo.parent.mkdir(parents=True, exist_ok=True)
    nuevo.write_bytes(descifrar(ruta.read_bytes(), secreto))
    conn = sqlite3.connect(str(nuevo), timeout=15)
    try:
        if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("la base restaurada no pasa la revisión")
        return conteos(conn)
    finally:
        conn.close()


def comparar(actual: dict, restaurado: dict) -> list:
    return [(t, actual.get(t), restaurado.get(t), actual.get(t) == restaurado.get(t))
            for t in sorted(set(actual) | set(restaurado))]


def main() -> None:
    import getpass
    ap = argparse.ArgumentParser(description="Restaura una copia cifrada.")
    ap.add_argument("copia")
    ap.add_argument("--db", default=str(settings.db_path))
    ap.add_argument("--nuevo", default="")
    ap.add_argument("--si", action="store_true", help="reemplaza sin preguntar")
    ap.add_argument("--clave", default="")
    args = ap.parse_args()
    ruta = Path(args.copia)
    db = Path(args.db)
    secreto = args.clave or settings.backup_key
    if not secreto:
        secreto = getpass.getpass("Clave de la copia: ")
    nuevo = Path(args.nuevo) if args.nuevo else db.parent / (db.stem + "_restaurado_" +
                                                             datetime.now(GUAYAQUIL).strftime("%Y%m%d_%H%M") + ".sqlite")
    conteo_nuevo = restaurar(ruta, secreto, nuevo)
    print("restaurada en: " + str(nuevo))
    actual: dict = {}
    if db.exists():
        conn = sqlite3.connect(str(db), timeout=15)
        try:
            actual = conteos(conn)
        finally:
            conn.close()
    for tabla, a, b, igual in comparar(actual, conteo_nuevo):
        print(f"tabla {tabla}: actual={a} restaurada={b} {'igual' if igual else 'DIFIERE'}")
    ok = args.si
    if not ok:
        ok = input("¿Reemplazar la base actual? (si/no): ").strip().lower() == "si"
    if ok and db.exists():
        previa = db.parent / (db.stem + ".previa_" + datetime.now(GUAYAQUIL).strftime("%Y%m%d_%H%M") + ".sqlite")
        shutil.copy2(db, previa)
        print("previa guardada en: " + str(previa))
        shutil.move(str(nuevo), str(db))
        print("base reemplazada: " + str(db))
    elif not ok:
        print("no se reemplazó; la restaurada queda en: " + str(nuevo))


if __name__ == "__main__":
    main()
