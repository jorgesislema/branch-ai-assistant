"""Base de datos SQLite: tablas de negocio (desde los contratos) y tablas de gobierno."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .contracts import load_contracts

SQL_TYPE = {"integer": "INTEGER", "number": "REAL", "id_text": "TEXT"}  # el resto se guarda como TEXT


def connect(path: Path | str) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: uvicorn atiende cada pedido en un hilo de su
    # grupo y el cierre de la conexion puede caer en otro hilo (SSE). Cada
    # pedido usa su propia conexion y transacciones cortas; WAL lo soporta.
    conn = sqlite3.connect(str(path), timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def table_order() -> list[str]:
    """Orden de carga: primero las tablas que otras necesitan (empresas antes que sucursales)."""
    contracts = load_contracts()
    done: list[str] = []
    pending = list(contracts)
    while pending:
        progressed = False
        for t in list(pending):
            deps = {c["references"] for c in contracts[t]["columns"] if c.get("references")} - {t}
            # vendedor_id y empleado_responsable apuntan a empleados; no hay ciclos reales
            if deps <= set(done):
                done.append(t)
                pending.remove(t)
                progressed = True
        if not progressed:
            raise RuntimeError(f"Ciclo en referencias: {pending}")
    return done


GOVERNANCE_DDL = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE,
  pw_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin','gerente','analista','auditor')),
  sucursal_id INTEGER,                    -- NULL = ve todas las sucursales
  mobile_allowed INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1,
  failed_logins INTEGER NOT NULL DEFAULT 0,
  locked_until TEXT,
  totp_secret TEXT,                       -- secreto TOTP en base32, NULL = sin alta
  totp_enabled INTEGER NOT NULL DEFAULT 0,
  must_change_password INTEGER NOT NULL DEFAULT 0,
  recovery_hashes TEXT,                   -- JSON con hashes sha256 de codigos de un solo uso
  last_login TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,            -- se guarda el hash, nunca el token
  user_id INTEGER NOT NULL REFERENCES users(id),
  csrf TEXT NOT NULL,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  ip TEXT, user_agent TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  username TEXT,
  action TEXT NOT NULL,
  target TEXT,
  detail TEXT,
  ip TEXT,
  prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL                      -- cadena de hashes: si alguien edita una fila, se rompe
);
CREATE TABLE IF NOT EXISTS upload_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  username TEXT,
  filename TEXT,
  sha256 TEXT,
  table_name TEXT,
  mode TEXT,
  rows_read INTEGER,
  rows_loaded INTEGER,
  status TEXT
);
CREATE TABLE IF NOT EXISTS ai_usage_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  username TEXT,
  purpose TEXT,
  model TEXT,
  prompt_sha256 TEXT,
  input_chars INTEGER,
  output_chars INTEGER,
  masked_items INTEGER,
  status TEXT,
  prompt_version TEXT NOT NULL DEFAULT 'v1',
  reasoning_tokens INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS report_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  username TEXT,
  title TEXT,
  status TEXT NOT NULL CHECK (status IN ('borrador','aprobado','enviado')),
  approved_by TEXT,
  recipients TEXT,
  path TEXT,
  hechos_sha TEXT
);
CREATE TABLE IF NOT EXISTS rag_chunks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,
  title TEXT,
  body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hallazgos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  clave TEXT NOT NULL UNIQUE,            -- regla + identificador, para reabrir si reaparece
  regla TEXT NOT NULL,
  manual TEXT,
  gravedad TEXT NOT NULL,
  estado TEXT NOT NULL DEFAULT 'Abierto' CHECK (estado IN ('Abierto','Plan de acción','En curso','Cerrado','Verificado')),
  responsable TEXT,
  compromiso TEXT,                       -- fecha YYYY-MM-DD
  plan TEXT,
  evidencia_path TEXT,
  evidencia_sha TEXT,
  nota TEXT,
  creado_ts TEXT NOT NULL,
  actualizado_ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS periodos_cerrados (
  mes TEXT PRIMARY KEY,                 -- YYYY-MM
  cerrado_por TEXT,
  motivo TEXT,
  ts TEXT NOT NULL
);
"""


def init_schema(conn: sqlite3.Connection) -> None:
    contracts = load_contracts()
    for t in table_order():
        cols = []
        for c in contracts[t]["columns"]:
            sql = f'"{c["name"]}" {SQL_TYPE.get(c["type"], "TEXT")}'
            if c.get("primary_key"):
                sql += " PRIMARY KEY"
            elif c.get("required"):
                sql += " NOT NULL"
            cols.append(sql)
        conn.execute(f'CREATE TABLE IF NOT EXISTS "{t}" ({", ".join(cols)})')
        for c in contracts[t]["columns"]:
            if c["name"] in ("id_sucursal", "id_servicio", "id_empleado") or c["type"] == "date" and "fecha" in c["name"]:
                conn.execute(f'CREATE INDEX IF NOT EXISTS ix_{t}_{c["name"]} ON "{t}" ("{c["name"]}")')
    conn.executescript(GOVERNANCE_DDL)
    # migracion: columnas nuevas de acceso si la base ya existia
    existentes = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    nuevas = {"totp_secret": "TEXT", "totp_enabled": "INTEGER NOT NULL DEFAULT 0",
              "must_change_password": "INTEGER NOT NULL DEFAULT 0",
              "recovery_hashes": "TEXT", "last_login": "TEXT"}
    for col, tipo in nuevas.items():
        if col not in existentes:
            conn.execute(f'ALTER TABLE users ADD COLUMN {col} {tipo}')
    rep_cols = {r[1] for r in conn.execute("PRAGMA table_info(report_log)").fetchall()}
    if "hechos_sha" not in rep_cols:
        conn.execute("ALTER TABLE report_log ADD COLUMN hechos_sha TEXT")
    # FTS5 para el RAG: busqueda de texto sin modelos de pago ni embeddings
    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS rag_fts USING fts5(title, body, content='rag_chunks', content_rowid='id', tokenize='unicode61 remove_diacritics 2')")
    conn.commit()
