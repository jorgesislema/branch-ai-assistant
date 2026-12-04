"""Carga de filas limpias a SQLite en una sola transaccion por tabla."""
from __future__ import annotations

import sqlite3

from .contracts import load_contracts


def load_table(conn: sqlite3.Connection, table: str, rows: list[dict], mode: str = "append") -> int:
    """Guarda filas ya validadas. Modos: append, upsert, replace.

    Todo ocurre en UNA transaccion: si algo falla, no queda nada a medias.
    Append falla si la clave ya existe. Devuelve filas cargadas.
    """
    if mode not in ("append", "upsert", "replace"):
        raise ValueError(f"modo invalido: {mode}")
    if not rows:
        if mode == "replace":
            with conn:
                conn.execute(f'DELETE FROM "{table}"')
        return 0
    contrato = load_contracts()[table]
    cols = [c["name"] for c in contrato["columns"]]
    pk = contrato["primary_key"]
    lugares = ", ".join(f'"{c}"' for c in cols)
    params = ", ".join(f":{c}" for c in cols)
    with conn:
        if mode == "replace":
            conn.execute(f'DELETE FROM "{table}"')
        if mode == "append":
            conn.executemany(
                f'INSERT INTO "{table}" ({lugares}) VALUES ({params})',
                [{c: r.get(c) for c in cols} for r in rows],
            )
        elif mode == "upsert":
            actualiza = ", ".join(f'"{c}"=excluded."{c}"' for c in cols if c != pk)
            conn.executemany(
                f'INSERT INTO "{table}" ({lugares}) VALUES ({params}) '
                f'ON CONFLICT("{pk}") DO UPDATE SET {actualiza}',
                [{c: r.get(c) for c in cols} for r in rows],
            )
        else:  # replace con filas
            conn.executemany(
                f'INSERT INTO "{table}" ({lugares}) VALUES ({params})',
                [{c: r.get(c) for c in cols} for r in rows],
            )
    return len(rows)
