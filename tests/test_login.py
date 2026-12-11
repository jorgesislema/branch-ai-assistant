"""Pruebas de la Tarea 24D (entrada): /login, cambio obligado, doble factor,
redireccion sin sesion y alcance por rol en pantallas."""
import re

import pytest


@pytest.fixture()
def base(tmp_path, monkeypatch):
    from app.config import settings
    db = tmp_path / "l.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "report_dir", tmp_path / "reports")
    monkeypatch.setattr(settings, "cookie_secure", False)
    from app.db import connect, init_schema
    from app.security import hash_clave
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed, must_change_password) VALUES (?,?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 0, 1))
    conn.commit()
    conn.close()
    from tools.seed import cargar_base
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp_path / "q")
    conn.close()
    yield tmp_path


def cliente():
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app, raise_server_exceptions=False)


def test_pagina_login_existe(base):
    c = cliente()
    r = c.get("/login")
    assert r.status_code == 200
    assert 'id="f-login"' in r.text and 'id="f-clave"' in r.text
    assert 'data-i18n="sesion.entrar"' in r.text


def test_sin_sesion_redirige_a_login(base):
    c = cliente()
    for pagina in ("/", "/resumen", "/ventas", "/auditoria", "/informes"):
        r = c.get(pagina, follow_redirects=False)
        assert r.status_code == 303, pagina
        assert r.headers["location"].startswith("/login?next="), (pagina, r.headers["location"])
    assert c.get("/login").status_code == 200
    assert c.get("/about").status_code == 200
    assert c.get("/demo-ui").status_code == 200


def test_flujo_admin_clave_y_doble_factor(base):
    from app.security import codigo_totp
    c = cliente()
    r = c.post("/api/login", json={"username": "admin", "password": "ClaveAdmin123456"})
    assert r.status_code == 200
    assert r.json()["must_change_password"] is True
    csrf = r.json()["csrf"]
    r = c.post("/api/change-password", json={"actual": "ClaveAdmin123456", "nueva": "ClaveNueva1234567"},
               headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    csrf = r.json()["csrf"]
    r = c.post("/api/totp/setup", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    secreto = r.json()["secret"]
    assert r.json()["otpauth"].startswith("otpauth://totp/")
    r = c.post("/api/totp/enable", json={"codigo": codigo_totp(secreto)},
               headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    assert len(r.json()["recovery"]) == 8
    # ahora el login exige el codigo
    c2 = cliente()
    mal = c2.post("/api/login", json={"username": "admin", "password": "ClaveNueva1234567"})
    assert mal.status_code == 401
    bien = c2.post("/api/login", json={"username": "admin", "password": "ClaveNueva1234567",
                                       "totp": codigo_totp(secreto)})
    assert bien.status_code == 200


def test_gerente_solo_su_sucursal_y_sin_admin(base):
    c = cliente()
    r = c.post("/api/login", json={"username": "admin", "password": "ClaveAdmin123456"})
    csrf = r.json()["csrf"]
    r = c.post("/api/users", json={"username": "ger1", "password": "ClaveGerente12345",
                                   "role": "gerente", "sucursal_id": 1, "mobile_allowed": 1},
               headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    assert c.post("/api/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    g = cliente()
    r = g.post("/api/login", json={"username": "ger1", "password": "ClaveGerente12345"})
    assert r.status_code == 200
    assert g.get("/resumen", follow_redirects=False).status_code == 200
    assert g.get("/api/users").status_code == 403
    r = g.get("/api/kpis", params={"ids": "ingresos_subtotal", "desde": "2027-01-01",
                                   "hasta": "2027-12-31", "sucursales": "2"})
    assert r.status_code == 403
    r = g.get("/api/kpis", params={"ids": "ingresos_subtotal", "desde": "2027-01-01",
                                   "hasta": "2027-12-31", "sucursales": "1"})
    assert r.status_code == 200


def test_celular_sin_permiso_ve_mensaje(base):
    from app.config import settings
    viejo = settings.mobile_policy_enforce
    settings.mobile_policy_enforce = True
    try:
        c = cliente()
        r = c.post("/api/login", json={"username": "admin", "password": "ClaveAdmin123456"},
                   headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)"})
        assert r.status_code == 403
        assert "celular" in r.json()["detail"].lower()
        r = c.get("/login")
        assert r.status_code == 200 and "acceso-error" in r.text
    finally:
        settings.mobile_policy_enforce = viejo
