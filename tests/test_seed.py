"""Pruebas de la Tarea 03: carga inicial y cuarentena."""
import csv
import sqlite3
from pathlib import Path

import pytest

from app.contracts import load_contracts
from app.db import connect, init_schema
from app.etl_load import load_table
from tools.seed import aplicar_synthetic, cargar_base

ESPERADO_BASE = {"empresas": 3, "sucursales": 8, "servicios": 12, "sucursal_servicio": 32,
                 "empleados": 40, "facturacion_clientes": 320, "compras_insumos": 100,
                 "servicios_basicos": 54, "eventos_mantenimiento": 120, "inventario_equipos": 105,
                 "quejas_reclamos": 80, "asistencia_personal": 83}
ESPERADO_SYN = {"facturacion_clientes": 521, "compras_insumos": 231, "servicios_basicos": 444,
                "eventos_mantenimiento": 166, "quejas_reclamos": 157, "asistencia_personal": 11363}


def _nueva_base(tmp_path: Path, synthetic: bool = False):
    db = tmp_path / "t.db"
    quar = tmp_path / "quarantine"
    conn = connect(db)
    init_schema(conn)
    resumen = cargar_base(conn, quar_dir=quar)
    if synthetic:
        aplicar_synthetic(conn)
    return conn, db, quar, resumen


def test_carga_base_conteos(tmp_path):
    conn, _, quar, resumen = _nueva_base(tmp_path)
    for t, n in ESPERADO_BASE.items():
        got = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        assert got == n, f"{t}: {got} != {n}"
    assert resumen["asistencia_personal"]["leidas"] == 84
    assert resumen["asistencia_personal"]["cuarentena"] == 1
    filas = list(open(quar / "asistencia_personal.csv", encoding="utf-8"))
    assert len(filas) == 2  # titulo + 1 fila
    conn.close()


def test_synthetic_totales(tmp_path):
    conn, _, _, _ = _nueva_base(tmp_path, synthetic=True)
    for t, n in ESPERADO_SYN.items():
        got = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        assert got == n, f"{t}: {got} != {n}"
    marca = conn.execute("SELECT valor FROM _meta WHERE clave='test_data'").fetchone()[0]
    assert marca == "1"
    conn.close()


def test_append_doble_falla_sin_danar(tmp_path):
    conn, _, _, _ = _nueva_base(tmp_path)
    antes = conn.execute('SELECT COUNT(*) FROM "empresas"').fetchone()[0]
    filas = [{"id_empresa": 1, "nombre": "x", "identificacion_fiscal": 1, "pais": "Ecuador",
              "moneda": "USD", "telefono": "1", "email": "a@b.c",
              "activa": 1, "creado_en": "2026-01-01", "actualizado_en": "2026-01-01"}]
    with pytest.raises(Exception):
        load_table(conn, "empresas", filas, mode="append")
    despues = conn.execute('SELECT COUNT(*) FROM "empresas"').fetchone()[0]
    assert antes == despues == 3
    conn.close()


def test_replace_deja_mismo_conteo(tmp_path):
    conn, _, _, _ = _nueva_base(tmp_path)
    filas = [dict(r) for r in conn.execute('SELECT * FROM "empresas"')]
    n = load_table(conn, "empresas", filas, mode="replace")
    assert n == 3
    assert conn.execute('SELECT COUNT(*) FROM "empresas"').fetchone()[0] == 3
    conn.close()
