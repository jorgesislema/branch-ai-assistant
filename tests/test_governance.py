"""Pruebas de la Tarea 07: enmascarado, catalogo, linaje y accesos."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.contracts import load_contracts
from app.db import connect, init_schema
from app.main import app
from app.masking import apply_masking, mask_value
from tools.seed import cargar_base


@pytest.fixture()
def base(tmp_path, monkeypatch):
    db = tmp_path / "t.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "cookie_secure", False)
    from app.security import hash_clave
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("ana", hash_clave("ClaveAna1234567"), "analista", 1))
    conn.commit()
    conn.close()
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp_path / "quarantine")
    conn.close()
    yield tmp_path


def login(usuario, clave):
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/login", json={"username": usuario, "password": clave})
    assert r.status_code == 200, r.text
    return c, r.json()["csrf"]


def test_enmascarado_por_rol():
    assert mask_value("cedula", "1712345678", "admin") == "1712345678"
    assert mask_value("cedula", "1712345678", "analista") == "171*****78"
    assert mask_value("salario_base", 482.0, "gerente") != 482.0
    assert mask_value("email", "ana@empresa.ec", "analista") == "an****@empresa.ec"
    assert mask_value("telefono", None, "analista") is None
    cols = load_contracts()["empleados"]["columns"]
    filas = [{"nombre_completo": "Ana Paz", "cedula": 1712345678, "salario_base": 482.0, "cargo": "Ventas"}]
    ana = apply_masking(filas, "analista", cols)
    assert ana[0]["cedula"] == "171*****78"
    assert ana[0]["cargo"] == "Ventas"
    adm = apply_masking(filas, "admin", cols)
    assert adm[0]["cedula"] == 1712345678


def test_catalogo_12_tablas(base):
    from app.contracts import load_contracts as _lc
    n = len(_lc())
    c, _ = login("ana", "ClaveAna1234567")
    r = c.get("/api/catalog")
    assert r.status_code == 200
    tablas = {t["tabla"]: t for t in r.json()["tablas"]}
    assert len(tablas) == n >= 12
    contratos = load_contracts()
    for t, spec in contratos.items():
        nombres = [x["nombre"] for x in tablas[t]["columnas"]]
        assert nombres == [x["name"] for x in spec["columns"]], t
    emp = next(x for x in tablas["empleados"]["columnas"] if x["nombre"] == "cedula")
    assert emp["clasificacion"] == "restricted" and emp["pii"] is True


def test_linaje_muestra_carga(base):
    c, csrf = login("ana", "ClaveAna1234567")
    from pathlib import Path
    bueno = (Path("data/synthetic/malos/00_bueno.csv")).read_bytes()
    head, *resto = bueno.decode("utf-8").splitlines()
    nuevas = []
    for i, l in enumerate(resto, start=92001):
        p = l.split(",")
        p[0] = str(i)
        nuevas.append(",".join(p))
    files = {"archivo": ("linaje.csv", ("\n".join([head] + nuevas)).encode(), "text/csv")}
    r = c.post("/api/upload/preview", files=files, headers={"X-CSRF-Token": csrf})
    pid = r.json()["id"]
    r2 = c.post("/api/upload/commit", json={"preview_id": pid, "mode": "upsert"}, headers={"X-CSRF-Token": csrf})
    assert r2.status_code == 200
    r3 = c.get("/api/lineage/facturacion_clientes")
    assert r3.status_code == 200
    cargas = r3.json()["cargas"]
    assert any(x["archivo"] == "linaje.csv" and x["usuario"] == "ana" and x["filas"] == len(nuevas) for x in cargas)


def test_accesos_inactivo_90d(base):
    conn = connect(settings.db_path)
    vieja = (datetime.now(timezone.utc) - timedelta(days=100)).isoformat()
    from app.security import hash_clave
    conn.execute("INSERT INTO users (username, pw_hash, role, last_login) VALUES (?,?,?,?)",
                 ("viejo", hash_clave("ClaveViejo12345"), "analista", vieja))
    conn.commit()
    conn.close()
    c, _ = login("admin", "ClaveAdmin123456")
    r = c.get("/api/governance/access-review")
    assert r.status_code == 200
    usuarios = {u["usuario"]: u for u in r.json()["usuarios"]}
    assert usuarios["viejo"]["inactivo_90d"] is True
    assert usuarios["admin"]["rol"] == "admin"
    c2, _ = login("ana", "ClaveAna1234567")
    assert c2.get("/api/governance/access-review").status_code == 403
