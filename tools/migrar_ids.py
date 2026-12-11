"""Convierte columnas de documentos (cedula, RUC) de INTEGER a TEXT.

Una base creada antes de la Tarea C1 guarda "0912345678" como 912345678 y se
pierde el cero inicial. Esta herramienta crea la tabla nueva con TEXT, copia
los datos rellenando con ceros a la izquierda hasta el largo fijo del
contrato, compara conteos y solo entonces reemplaza la tabla vieja.

Rellenar con ceros es seguro solo porque el largo es fijo (10 cedula,
13 RUC): todo valor de menos digitos perdio exactamente esos ceros.

Uso:
  python tools/migrar_ids.py                  (base de .env)
  python tools/migrar_ids.py --db OTRA.db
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

from app.audit import registra  # noqa: E402
from app.config import settings  # noqa: E402
from app.contracts import load_contracts  # noqa: E402
from app.db import connect  # noqa: E402

GUAYAQUIL = ZoneInfo("America/Guayaquil")


def columnas_objetivo() -> list[tuple[str, str, int]]:
    """Tablas y columnas id_text del contrato con su largo fijo."""
    out = []
    for tabla, spec in load_contracts().items():
        for c in spec["columns"]:
            if c.get("type") == "id_text" and c.get("largo"):
                out.append((tabla, c["name"], int(c["largo"])))
    return out


def _info_col(conn: sqlite3.Connection, tabla: str, col: str) -> dict | None:
    for r in conn.execute(f'PRAGMA table_info("{tabla}")'):
        if r[1] == col:
            return {"tipo": (r[2] or "").upper(), "nulo": not r[3], "pk": bool(r[5])}
    return None


def migra_tabla(conn: sqlite3.Connection, tabla: str, col: str, largo: int) -> dict:
    """Pasa una columna a TEXT con ceros a la izquierda. Devuelve el resumen."""
    info = _info_col(conn, tabla, col)
    if info is None:
        return {"tabla": tabla, "columna": col, "estado": "sin_columna"}
    malos = conn.execute(
        f'SELECT COUNT(*) FROM "{tabla}" WHERE "{col}" IS NOT NULL'
        f' AND ("{col}" GLOB "*[^0-9]*" OR length(CAST("{col}" AS TEXT)) > ?)',
        (largo,)).fetchone()[0]
    if malos:
        raise ValueError(f"{tabla}.{col}: {malos} valores no numericos o mas largos que {largo}")
    total = conn.execute(f'SELECT COUNT(*) FROM "{tabla}"').fetchone()[0]
    con_valor = conn.execute(f'SELECT COUNT(*) FROM "{tabla}" WHERE "{col}" IS NOT NULL').fetchone()[0]
    # tabla nueva con el mismo esquema pero la columna en TEXT
    cols = []
    for r in conn.execute(f'PRAGMA table_info("{tabla}")'):
        nombre, tipo, nulo, pk = r[1], (r[2] or "").upper(), r[3], r[5]
        if nombre == col:
            tipo = "TEXT"
        parte = f'"{nombre}" {tipo}'
        if pk:
            parte += " PRIMARY KEY"
        elif nulo:
            parte += " NOT NULL"
        cols.append(parte)
    nueva = f"{tabla}_nueva_ids"
    conn.execute(f'DROP TABLE IF EXISTS "{nueva}"')
    conn.execute(f'CREATE TABLE "{nueva}" ({", ".join(cols)})')
    nombres = [r[1] for r in conn.execute(f'PRAGMA table_info("{tabla}")')]
    selectos = [(f"substr('00000000000000000000' || CAST(\"{col}\" AS TEXT), -{largo})"
                 if n == col else f'"{n}"') for n in nombres]
    conn.execute(f'INSERT INTO "{nueva}" SELECT {", ".join(selectos)} FROM "{tabla}"')
    # verifica antes de reemplazar: conteos y largos exactos
    n_nueva = conn.execute(f'SELECT COUNT(*) FROM "{nueva}"').fetchone()[0]
    n_valor = conn.execute(f'SELECT COUNT(*) FROM "{nueva}" WHERE "{col}" IS NOT NULL').fetchone()[0]
    n_largo = conn.execute(
        f'SELECT COUNT(*) FROM "{nueva}" WHERE "{col}" IS NOT NULL AND length("{col}") != ?',
        (largo,)).fetchone()[0]
    if n_nueva != total or n_valor != con_valor or n_largo:
        conn.execute(f'DROP TABLE "{nueva}"')
        raise ValueError(f"{tabla}.{col}: la copia no coincide (filas {n_nueva}/{total})")
    conn.execute(f'DROP TABLE "{tabla}"')
    conn.execute(f'ALTER TABLE "{nueva}" RENAME TO "{tabla}"')
    return {"tabla": tabla, "columna": col, "estado": "migrada", "filas": total}


def migra_mapa(conn: sqlite3.Connection) -> dict:
    """powerbi_cliente_map.ruc tambien era INTEGER: lo deja como TEXT."""
    hay = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='powerbi_cliente_map'").fetchone()
    if not hay:
        return {"tabla": "powerbi_cliente_map", "estado": "sin_tabla"}
    tipo = ""
    for r in conn.execute('PRAGMA table_info("powerbi_cliente_map")'):
        if r[1] == "ruc":
            tipo = (r[2] or "").upper()
    if tipo == "TEXT":
        return {"tabla": "powerbi_cliente_map", "estado": "ya_texto"}
    conn.execute("ALTER TABLE powerbi_cliente_map RENAME TO powerbi_cliente_map_viejo")
    conn.execute("CREATE TABLE powerbi_cliente_map (ruc TEXT PRIMARY KEY, sk TEXT NOT NULL)")
    conn.execute("INSERT INTO powerbi_cliente_map SELECT CAST(ruc AS TEXT), sk FROM powerbi_cliente_map_viejo")
    n1 = conn.execute("SELECT COUNT(*) FROM powerbi_cliente_map_viejo").fetchone()[0]
    n2 = conn.execute("SELECT COUNT(*) FROM powerbi_cliente_map").fetchone()[0]
    if n1 != n2:
        raise ValueError("powerbi_cliente_map: la copia no coincide")
    conn.execute("DROP TABLE powerbi_cliente_map_viejo")
    return {"tabla": "powerbi_cliente_map", "estado": "migrada", "filas": n2}


def migrar(db: Path, usuario: str = "admin") -> dict:
    """Migra la base. Hace copia de respaldo primero y deja todo en bitacora."""
    sello = datetime.now(GUAYAQUIL).strftime("%Y%m%d_%H%M%S")
    respaldo = db.parent / f"{db.stem}_antes_ids_{sello}{db.suffix}"
    shutil.copy2(db, respaldo)
    conn = connect(db)
    try:
        resumen = []
        for tabla, col, largo in columnas_objetivo():
            hay = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (tabla,)).fetchone()
            if hay:
                resumen.append(migra_tabla(conn, tabla, col, largo))
        resumen.append(migra_mapa(conn))
        conn.commit()
        detalle = "; ".join(f"{r['tabla']}.{r.get('columna', '')}={r['estado']}" for r in resumen)
        registra(conn, usuario, "migrar_ids", str(db), f"respaldo={respaldo.name} {detalle}", "")
        return {"respaldo": str(respaldo), "tablas": resumen}
    finally:
        conn.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Convierte cedula y RUC de INTEGER a TEXT con ceros.")
    ap.add_argument("--db", default=str(settings.db_path))
    ap.add_argument("--usuario", default="admin")
    args = ap.parse_args()
    res = migrar(Path(args.db), args.usuario)
    print("respaldo: " + res["respaldo"])
    for r in res["tablas"]:
        print(f"{r['tabla']}.{r.get('columna', '')}: {r['estado']}" + (f" ({r['filas']} filas)" if "filas" in r else ""))


if __name__ == "__main__":
    main()
