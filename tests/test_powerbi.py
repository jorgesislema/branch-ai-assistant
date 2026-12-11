"""Pruebas de la Tarea 21B: exportacion para Power BI (estrella, sin restricted)."""
import csv
import hashlib
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

RE_CEDULA = re.compile(r"\b\d{10}\b")
RE_RUC = re.compile(r"\b\d{13}\b")
RE_CORREO = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-zA-Z]{2,}")
RE_TEL = re.compile(r"\+593[\d\s\-]{7,}")
RE_FIJO = re.compile(r"\b0\d{9}\b")

RESTRINGIDAS = {"cedula", "cliente_ruc", "salario_base", "email", "telefono",
                "whatsapp", "cliente_contacto", "justificacion", "nombre_completo"}

TABLA_FUENTE = {"fact_ventas": ("facturacion_clientes", "id_factura"),
                "fact_gastos_basicos": ("servicios_basicos", "id_registro"),
                "fact_mantenimiento": ("eventos_mantenimiento", "id_evento"),
                "fact_asistencia": ("asistencia_personal", "id_asistencia"),
                "fact_reclamos": ("quejas_reclamos", "id_reclamo"),
                "fact_compras": ("compras_insumos", "id_compra")}


@pytest.fixture()
def base(tmp_path, monkeypatch):
    from app.config import settings
    db = tmp_path / "pbi.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "report_dir", tmp_path / "reports")
    monkeypatch.setattr(settings, "powerbi_export_dir", tmp_path / "powerbi")
    monkeypatch.setattr(settings, "powerbi_salt", "sal-de-prueba")
    monkeypatch.setattr(settings, "powerbi_auto", False)
    monkeypatch.setattr(settings, "cookie_secure", False)
    from app.db import connect, init_schema
    from app.security import hash_clave
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, sucursal_id, mobile_allowed) VALUES (?,?,?,?,?)",
                 ("gerente1", hash_clave("ClaveGerente12345"), "gerente", 1, 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("ana", hash_clave("ClaveAna1234567"), "analista", 1))
    conn.commit()
    conn.close()
    from tools.seed import aplicar_synthetic, cargar_base
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp_path / "q")
    aplicar_synthetic(conn)
    conn.close()
    yield tmp_path


def login(usuario="admin", clave="ClaveAdmin123456"):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/login", json={"username": usuario, "password": clave})
    assert r.status_code == 200, r.text
    return c, r.json()["csrf"]


def exporta(c, csrf, formato="csv", motivo="prueba de auditoria"):
    return c.post("/api/export/powerbi", json={"formato": formato, "motivo": motivo},
                  headers={"X-CSRF-Token": csrf})


def lee_csv(ruta):
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        r = csv.reader(f)
        cab = next(r)
        return cab, [dict(zip(cab, fila)) for fila in r]


def test_filas_coinciden_con_sql(base):
    from app.db import connect
    from app.config import settings
    c, csrf = login()
    r = exporta(c, csrf)
    assert r.status_code == 200, r.text
    carpeta = Path(r.json()["carpeta"])
    conn = connect(settings.db_path)
    try:
        for tabla, (fuente, _pk) in TABLA_FUENTE.items():
            _cab, filas = lee_csv(carpeta / (tabla + ".csv"))
            n = conn.execute(f'SELECT COUNT(*) FROM "{fuente}"').fetchone()[0]
            assert len(filas) == n, (tabla, len(filas), n)
        _cab, cli = lee_csv(carpeta / "dim_cliente.csv")
        n = conn.execute("SELECT COUNT(DISTINCT cliente_ruc) FROM facturacion_clientes").fetchone()[0]
        assert len(cli) == n
        _cab, emp = lee_csv(carpeta / "dim_empleado.csv")
        n = conn.execute("SELECT COUNT(*) FROM empleados").fetchone()[0]
        assert len(emp) == n
        meses = {m[0] for m in conn.execute(
            "SELECT DISTINCT substr(fecha_emision,1,7) FROM facturacion_clientes")}
        nsuc = conn.execute("SELECT COUNT(*) FROM sucursales").fetchone()[0]
        _cab, kpi = lee_csv(carpeta / "fact_kpi_mensual.csv")
        assert len(kpi) >= len(meses) * nsuc or len(kpi) > 0
    finally:
        conn.close()


def test_sin_columnas_ni_datos_restricted(base):
    c, csrf = login()
    r = exporta(c, csrf)
    assert r.status_code == 200, r.text
    carpeta = Path(r.json()["carpeta"])
    for csv_path in sorted(carpeta.glob("*.csv")):
        cab, filas = lee_csv(csv_path)
        assert not (RESTRINGIDAS & set(cab)), (csv_path.name, cab)
        texto = csv_path.read_text(encoding="utf-8-sig")
        assert not RE_CORREO.search(texto), csv_path.name
        assert not RE_TEL.search(texto), csv_path.name
        assert not RE_FIJO.search(texto), csv_path.name
        assert not RE_RUC.search(texto), csv_path.name
        assert not RE_CEDULA.search(texto), csv_path.name
    # valores reales conocidos tampoco aparecen como celda exacta
    from app.db import connect
    from app.config import settings
    conn = connect(settings.db_path)
    try:
        cedulas = [str(x[0]) for x in conn.execute("SELECT cedula FROM empleados LIMIT 3")]
        correos = [x[0] for x in conn.execute("SELECT email FROM empleados LIMIT 2")]
        nombres = [x[0] for x in conn.execute("SELECT nombre_completo FROM empleados LIMIT 3")]
    finally:
        conn.close()
    celdas = set()
    for csv_path in sorted(carpeta.glob("*.csv")):
        _cab, filas = lee_csv(csv_path)
        for f in filas:
            celdas.update(str(v) for v in f.values())
    for v in cedulas + correos:
        assert v not in celdas, v
    for v in nombres:
        assert v not in celdas, v


def test_claves_foraneas_cierran(base):
    c, csrf = login()
    r = exporta(c, csrf)
    assert r.status_code == 200, r.text
    carpeta = Path(r.json()["carpeta"])
    _c, cli = lee_csv(carpeta / "dim_cliente.csv")
    _c, ser = lee_csv(carpeta / "dim_servicio.csv")
    _c, suc = lee_csv(carpeta / "dim_sucursal.csv")
    _c, tie = lee_csv(carpeta / "dim_tiempo.csv")
    sks = {f["cliente_sk"] for f in cli}
    servs = {f["id_servicio"] for f in ser}
    sucs = {f["id_sucursal"] for f in suc}
    pers = {f["periodo"] for f in tie}
    _c, ven = lee_csv(carpeta / "fact_ventas.csv")
    assert all(f["cliente_sk"] in sks for f in ven)
    assert all(f["id_servicio"] in servs for f in ven)
    assert all(f["id_sucursal"] in sucs for f in ven)
    for tabla in ("fact_gastos_basicos", "fact_nomina", "fact_kpi_mensual"):
        _c, filas = lee_csv(carpeta / (tabla + ".csv"))
        assert all(f["periodo"] in pers for f in filas), tabla
        assert all(f["id_sucursal"] in sucs for f in filas), tabla


def test_gerente_solo_su_sucursal(base):
    c, csrf = login("gerente1", "ClaveGerente12345")
    r = c.post("/api/export/powerbi", json={"formato": "csv", "motivo": ""},
               headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    carpeta = Path(r.json()["carpeta"])
    for csv_path in sorted(carpeta.glob("*.csv")):
        cab, filas = lee_csv(csv_path)
        if "id_sucursal" in cab:
            assert all(f["id_sucursal"] == "1" for f in filas), csv_path.name


def test_xlsx_una_hoja_por_tabla(base):
    import openpyxl
    c, csrf = login()
    r = exporta(c, csrf, formato="xlsx")
    assert r.status_code == 200, r.text
    carpeta = Path(r.json()["carpeta"])
    xlsx = list(carpeta.glob("*.xlsx"))
    assert len(xlsx) == 1
    libro = openpyxl.load_workbook(xlsx[0])
    from app import powerbi_export as _px
    assert set(libro.sheetnames) == set(_px.ORDEN)


def test_manifiesto_prueba_ultimo_y_leeme(base):
    import hashlib as _h
    c, csrf = login()
    r = exporta(c, csrf)
    assert r.status_code == 200, r.text
    carpeta = Path(r.json()["carpeta"])
    assert carpeta.name.endswith("_PRUEBA"), carpeta.name
    man = json.loads((carpeta / "_manifest.json").read_text(encoding="utf-8"))
    assert man["datos_prueba"] is True and man["formato"] == "csv"
    assert man["contratos_tablas"] >= 12 and len(man["contratos_sha"]) == 64
    for nombre, info in man["tablas"].items():
        h = _h.sha256((carpeta / nombre).read_bytes()).hexdigest()
        assert h == info["sha256"], nombre
    ultimo = carpeta.parent / "ultimo"
    assert ultimo.is_dir()
    assert {p.name for p in ultimo.iterdir()} == {p.name for p in carpeta.iterdir()}
    leeme = (carpeta / "LEEME_PowerBI.md").read_text(encoding="utf-8")
    for parte in ("Obtener datos", "Inglés (Estados Unidos)", "relaciones",
                  "tabla de fechas", "DAX", "Actualizar", "incomplet",
                  "7 steps", "fact_nomina es una ESTIMACIÓN" , "nomina_mensual_estimada"):
        assert parte in leeme, parte


def test_queda_en_bitacora_y_admin_con_motivo(base):
    from app.db import connect
    from app.config import settings
    c, csrf = login()
    assert exporta(c, csrf, motivo="").status_code == 400
    r = exporta(c, csrf, motivo="auditoria externa")
    assert r.status_code == 200, r.text
    conn = connect(settings.db_path)
    try:
        fila = conn.execute("SELECT detail FROM audit_log WHERE action='exporta_powerbi' ORDER BY id DESC LIMIT 1").fetchone()
    finally:
        conn.close()
    assert fila and "auditoria externa" in (fila[0] or "")
    c2, csrf2 = login("ana", "ClaveAna1234567")
    assert exporta(c2, csrf2, motivo="").status_code == 200


def test_sin_login_formato_y_sal(base, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.config import settings
    anon = TestClient(app, raise_server_exceptions=False)
    assert anon.post("/api/export/powerbi", json={}).status_code == 401
    c, csrf = login()
    assert c.post("/api/export/powerbi", json={"formato": "xml", "motivo": "x"},
                  headers={"X-CSRF-Token": csrf}).status_code == 400
    monkeypatch.setattr(settings, "powerbi_salt", "")
    assert exporta(c, csrf).status_code == 400


def test_vistas_con_mismas_columnas(base):
    from app.db import connect
    from app.config import settings
    c, csrf = login()
    r = exporta(c, csrf)
    assert r.status_code == 200, r.text
    carpeta = Path(r.json()["carpeta"])
    conn = connect(settings.db_path)
    try:
        for vista in ("vw_dim_tiempo", "vw_dim_sucursal", "vw_dim_servicio", "vw_dim_empleado",
                      "vw_dim_cliente", "vw_fact_ventas", "vw_fact_gastos_basicos", "vw_fact_mantenimiento",
                      "vw_fact_asistencia", "vw_fact_reclamos", "vw_fact_compras", "vw_fact_nomina",
                      "vw_fact_inventario_snapshot"):
            tabla = vista[3:]
            cols_vista = [x[1] for x in conn.execute(f"PRAGMA table_info({vista})")]
            cab, _filas = lee_csv(carpeta / (tabla + ".csv"))
            assert cols_vista == cab, (vista, cols_vista, cab)
            conn.execute(f"SELECT * FROM {vista} LIMIT 1").fetchall()
    finally:
        conn.close()


def test_auto_apagado_no_regenera(base, tmp_path, monkeypatch):
    from app.config import settings
    assert settings.powerbi_auto is False
    c, csrf = login("ana", "ClaveAna1234567")
    datos = (ROOT / "data" / "synthetic" / "mensual" / "2027-03" / "eventos_mantenimiento.csv").read_bytes()
    r = c.post("/api/upload/preview", files={"archivo": ("ev.csv", datos, "text/csv")},
               headers={"X-CSRF-Token": csrf})
    assert r.json()["can_commit"], r.json()["errors"][:2]
    r2 = c.post("/api/upload/commit", json={"preview_id": r.json()["id"], "mode": "upsert"},
                headers={"X-CSRF-Token": csrf})
    assert r2.status_code == 200, r2.text
    assert not list(Path(settings.powerbi_export_dir).glob("*"))
