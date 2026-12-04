"""Pruebas de la Tarea 08: motor de KPIs contra calculo manual y sinteticos."""
import csv
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import connect, init_schema
from app.kpis import kpi
from app.main import app
from tools.seed import aplicar_synthetic, cargar_base

ROOT = Path(__file__).resolve().parent.parent
ESP = ROOT / "data" / "synthetic" / "esperado_kpis_mensual.csv"


def mini_db(tmp_path):
    db = tmp_path / "mini.db"
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO empresas VALUES (1,'E',1,'Ecuador','USD','1','e@x.com',1,'2027-01-01','2027-01-01')")
    conn.execute("INSERT INTO sucursales VALUES (1,1,'S','D','C','P','Ecuador','1','1','e@x.com','H',0,0,1,'2027-01-01','2027-01-01')")
    conn.execute("INSERT INTO servicios VALUES (1,'S','D','Soporte','hora',100.0,'USD',60,1,'2027-01-01','2027-01-01')")
    conn.execute("INSERT INTO empleados VALUES (8,1,'Vendedor Uno',1000000001,'Vendedor','Ventas','2020-01-01',1000.0,'Tiempo completo','v@x.com','1','Activo','2027-01-01')")
    conn.execute("INSERT INTO facturacion_clientes VALUES (1,1,1,'001-001-1','2027-03-05','2027-04-04','C',1,2,100.0,200.0,15,30.0,230.0,'Pagada','2027-03-10',5,'Efectivo',8,'2027-03-05')")
    conn.execute("INSERT INTO facturacion_clientes VALUES (2,1,1,'001-001-2','2027-04-02','2027-05-02','C',1,1,50.0,50.0,15,7.5,57.5,'Pagada','2027-04-04',2,'Efectivo',8,'2027-04-02')")
    conn.execute("INSERT INTO compras_insumos VALUES (1,1,'2027-03-10','P','Oficina','D',1,40.0,40.0,'Efectivo','F-1','Pagado','2027-03-10')")
    import calendar
    n = 0
    for d in range(1, calendar.monthrange(2027, 3)[1] + 1):
        f = date(2027, 3, d)
        if f.weekday() >= 5:
            continue
        n += 1
        aus = 8.0 if d == 3 else 0.0
        est = "Falta" if d == 3 else "Presente"
        conn.execute("INSERT INTO asistencia_personal (id_asistencia,id_empleado,id_sucursal,fecha,dia_semana,tipo_jornada,estado,minutos_almuerzo,horas_programadas,horas_trabajadas,horas_extra,horas_ausencia,minutos_tardanza,es_feriado,observaciones,creado_en) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (n, 8, 1, f.isoformat(), "X", "Normal", est, 0, 8.0, 8.0 - aus, 0.0, aus, 0, 0, "", f.isoformat()))
    conn.commit()
    return conn


def test_manual_pandas(tmp_path):
    pd = pytest.importorskip("pandas")
    conn = mini_db(tmp_path)
    df = pd.read_sql_query("SELECT * FROM facturacion_clientes", conn)
    df["mes"] = df["fecha_emision"].str[:7]
    esp_ing = df.groupby("mes")["subtotal"].sum().to_dict()
    r = kpi(conn, "ingresos_subtotal", "2027-03-01", "2027-04-30", [1])
    assert r["value"] == 250.0
    assert {t["mes"]: t["valor"] for t in r["trend"]} == {"2027-03": 200.0, "2027-04": 50.0}
    assert esp_ing == {"2027-03": 200.0, "2027-04": 50.0}
    gastos = pd.read_sql_query("SELECT * FROM compras_insumos", conn)["monto_total"].sum() + 1000.0 * 2
    esp_margen = round(100 * (250.0 - gastos) / 250.0, 2)
    r = kpi(conn, "margen_operativo_pct", "2027-03-01", "2027-04-30", [1])
    assert r["value"] == esp_margen == -716.0
    asis = pd.read_sql_query("SELECT * FROM asistencia_personal", conn)
    esp_aus = round(100 * asis["horas_ausencia"].sum() / asis["horas_programadas"].sum(), 2)
    r = kpi(conn, "ausentismo_pct", "2027-03-01", "2027-03-31", [1])
    assert r["value"] == esp_aus == round(100 * 8 / (23 * 8), 2)
    assert all(t.get("insuficiente") is False for t in r["trend"])
    conn.close()


@pytest.fixture(scope="module")
def syn_db(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("syn")
    db = tmp / "s.db"
    conn = connect(db)
    init_schema(conn)
    cargar_base(conn, quar_dir=tmp / "q")
    aplicar_synthetic(conn)
    conn.close()
    return db


def test_synthetic_mes_a_mes(syn_db):
    conn = connect(syn_db)
    mapa = {"facturas_emitidas": "facturas_emitidas", "ingresos_subtotal": "ingresos_subtotal",
            "iva": "iva_recaudado", "servicios_prestados": "servicios_prestados",
            "compras_monto": "gastos_insumos", "servicios_basicos_monto": "gastos_servicios_basicos",
            "mantenimiento_costo": "gastos_mantenimiento", "horas_parado": "horas_parado",
            "eventos_mantenimiento": "eventos_mantenimiento", "reclamos_recibidos": "reclamos_recibidos",
            "compensaciones": "compensaciones_clientes", "satisfaccion_promedio": "satisfaccion_promedio",
            "horas_trabajadas": "horas_trabajadas", "horas_extra": "horas_extra",
            "horas_programadas": None, "horas_ausencia": None, "filas_asistencia": None}
    with open(ESP, encoding="utf-8", newline="") as fh:
        filas = [r for r in csv.DictReader(fh) if r["mes"] >= "2027-01"]
    scope = [1, 2, 3, 4, 5]
    for col, kid in mapa.items():
        if kid is None:
            continue
        r = kpi(conn, kid, "2027-01-01", "2027-12-31", scope)
        trend = {t["mes"]: t["valor"] for t in r["trend"]}
        for f in filas:
            esp = float(f[col]) if f[col] not in ("", None) else None
            got = trend[f["mes"]]
            if esp is None:
                assert got is None, (kid, f["mes"], got)
            else:
                assert got is not None and abs(got - round(esp, 2)) < 0.011, (kid, f["mes"], got, esp)
    conn.close()


def test_gerente_solo_su_sucursal(syn_db, tmp_path, monkeypatch):
    from app.security import hash_clave
    monkeypatch.setattr(settings, "db_path", syn_db)
    monkeypatch.setattr(settings, "cookie_secure", False)
    conn = connect(syn_db)
    conn.execute("INSERT OR IGNORE INTO users (username, pw_hash, role, sucursal_id, mobile_allowed) VALUES (?,?,?, ?,?)",
                 ("gerente1", hash_clave("ClaveGerente12345"), "gerente", 1, 1))
    conn.commit()
    conn.close()
    c = TestClient(app, raise_server_exceptions=False)
    assert c.post("/api/login", json={"username": "gerente1", "password": "ClaveGerente12345"}).status_code == 200
    r = c.get("/api/kpis", params={"ids": "ingresos_subtotal", "desde": "2027-01-01", "hasta": "2027-03-31"})
    assert r.status_code == 200
    conn = connect(syn_db)
    esp = kpi(conn, "ingresos_subtotal", "2027-01-01", "2027-03-31", [1])["value"]
    conn.close()
    assert r.json()["kpis"]["ingresos_subtotal"]["value"] == esp
    r2 = c.get("/api/kpis", params={"ids": "ingresos_subtotal", "sucursales": "2"})
    assert r2.status_code == 403


def test_sin_datos_null(syn_db):
    conn = connect(syn_db)
    r = kpi(conn, "ingresos_subtotal", "2030-01-01", "2030-01-31", [1, 2, 3])
    assert r["value"] is None and r["status"] == "sin_datos"
    conn.close()


def test_hallazgos_reales():
    conn = connect("data/branch.db")
    sat = kpi(conn, "satisfaccion_promedio", "2022-01-01", "2026-12-31", [1, 2, 3, 4, 5])["value"]
    assert sat == 4.06
    assert kpi(conn, "iva_correcto_pct", "2022-01-01", "2026-12-31", [1, 2, 3, 4, 5])["value"] == 100.0
    bajo = kpi(conn, "empleados_bajo_sbu", "2026-01-01", "2026-12-31", [1, 2, 3, 4, 5, 6, 7, 8])
    import sqlite3
    n = conn.execute("SELECT COUNT(*) FROM empleados WHERE tipo_contrato='Tiempo completo' AND salario_base < 482").fetchone()[0]
    assert bajo["value"] == n and n >= 2
    conn.close()


def test_sin_numeros_fijos():
    import re
    for f in ["app/kpis.py", "app/eda.py"]:
        texto = Path(f).read_text(encoding="utf-8")
        assert not re.search(r"\b470\b", texto), f
        assert "0.1115" not in texto and "0,1115" not in texto, f
    assert "482" not in Path("app/kpis.py").read_text(encoding="utf-8")


def test_catalogo_conteos():
    import json
    r = json.loads(Path("app/kpi_catalog.json").read_text(encoding="utf-8"))["resumen"]
    assert (r["total"], r["listos"], r["etl"], r["falta"]) == (158, 102, 53, 3)
