"""Pruebas de la Tarea A2: GET /api/status/rango (periodo con datos)."""
import re

import pytest

from app.config import settings
from app.db import connect, init_schema
from app.security import hash_clave

MES = re.compile(r"^\d{4}-\d{2}$")


@pytest.fixture()
def base(tmp_path, monkeypatch):
    db = tmp_path / "r.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "cookie_secure", False)
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, sucursal_id, mobile_allowed) VALUES (?,?,?,?,?)",
                 ("gerente1", hash_clave("ClaveGerente12345"), "gerente", 1, 1))
    conn.commit()
    conn.close()
    from tools.seed import cargar_base
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp_path / "q")
    conn.close()
    return tmp_path


def login(usuario="admin", clave="ClaveAdmin123456"):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/login", json={"username": usuario, "password": clave})
    assert r.status_code == 200, r.text
    return c


def test_rango_admin(base):
    c = login()
    r = c.get("/api/status/rango")
    assert r.status_code == 200, r.text
    j = r.json()
    assert MES.match(j["desde"]) and MES.match(j["hasta"])
    assert j["desde"] <= j["hasta"]
    assert j["hasta"] == "2026-12"


def test_rango_sucursal_dentro_del_total(base):
    c = login()
    total = c.get("/api/status/rango").json()
    c1 = login("gerente1", "ClaveGerente12345")
    r = c1.get("/api/status/rango")
    assert r.status_code == 200, r.text
    j = r.json()
    assert MES.match(j["desde"]) and MES.match(j["hasta"])
    assert total["desde"] <= j["desde"] <= j["hasta"] <= total["hasta"]


def test_rango_vacia(tmp_path, monkeypatch):
    db = tmp_path / "v.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "cookie_secure", False)
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.commit()
    conn.close()
    c = login()
    r = c.get("/api/status/rango")
    assert r.status_code == 200, r.text
    assert r.json() == {"desde": None, "hasta": None}


def test_rango_sin_sesion(base):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, raise_server_exceptions=False)
    r = c.get("/api/status/rango")
    assert r.status_code == 401
