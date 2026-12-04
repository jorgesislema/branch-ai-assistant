"""Pruebas 04A (acceso) y 04B (bitacora, cabeceras, celulares)."""
import base64
import hashlib
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.audit import ancla_ok, registra, verifica
from app.auth_routes import asegura_admin
from app.config import settings
from app.db import connect, init_schema
from app.main import app
from app.security import codigo_totp, hash_clave, valida_clave, verifica_clave, verifica_totp


@pytest.fixture()
def base(tmp_path, monkeypatch):
    db = tmp_path / "t.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "max_login_failures", 5)
    monkeypatch.setattr(settings, "lockout_minutes", 15)
    monkeypatch.setattr(settings, "session_minutes", 60)
    monkeypatch.setattr(settings, "mobile_policy_enforce", True)
    monkeypatch.setattr(settings, "cookie_secure", False)
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, sucursal_id, mobile_allowed) VALUES (?,?,?,?,?)",
                 ("admin", hash_clave("ClaveInicial12345"), "admin", None, 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, sucursal_id, mobile_allowed) VALUES (?,?,?,?,?)",
                 ("gerente1", hash_clave("ClaveGerente12345"), "gerente", 1, 0))
    conn.commit()
    conn.close()
    yield db
    app.dependency_overrides.clear()


def cliente():
    return TestClient(app, raise_server_exceptions=False)


def test_clave_comun_y_usuario(tmp_path, base):
    assert valida_clave("otro", "password", False) is not None
    assert valida_clave("nadie", "Torre Segura SinNombre1", True) is None
    assert valida_clave("carlos", "carlos SEGURO 12345", True) is not None
    assert valida_clave("u", "corta", True) is not None


def test_bloqueo_tras_fallos(base):
    c = cliente()
    for _ in range(5):
        r = c.post("/api/login", json={"username": "gerente1", "password": "mala-incorrecta-1"})
        assert r.status_code == 401
    r = c.post("/api/login", json={"username": "gerente1", "password": "ClaveGerente12345"})
    assert r.status_code == 403
    assert "bloque" in r.json()["detail"].lower()


def test_sin_cookie_401_sin_csrf_403(base):
    c = cliente()
    assert c.get("/api/me").status_code == 401
    r = c.post("/api/login", json={"username": "gerente1", "password": "ClaveGerente12345"})
    assert r.status_code == 200
    csrf = r.json()["csrf"]
    # sin csrf en POST protegido
    r2 = c.post("/api/change-password", json={"actual": "x", "nueva": "y"})
    assert r2.status_code == 403
    r3 = c.post("/api/change-password", headers={"X-CSRF-Token": csrf}, json={"actual": "x", "nueva": "y"})
    assert r3.status_code in (400, 401)


def test_gerente_scope_y_admin_no_baja(base):
    from app.auth_routes import branch_scope
    assert branch_scope({"sucursal_id": 1}) == [1]
    assert branch_scope({"sucursal_id": None}) is None
    c = cliente()
    r = c.post("/api/login", json={"username": "admin", "password": "ClaveInicial12345"})
    csrf = r.json()["csrf"]
    me = c.get("/api/me").json()
    r2 = c.put(f"/api/users/{me['id']}", headers={"X-CSRF-Token": csrf}, json={"role": "analista"})
    assert r2.status_code == 400


def test_totp_vectores_rfc6238():
    secreto = base64.b32encode(b"12345678901234567890").decode()
    casos = [(59, "94287082"), (1111111109, "07081804"), (1111111111, "14050471"),
             (1234567890, "89005924"), (2000000000, "69279037"), (20000000000, "65353130")]
    for t, esperado in casos:
        assert codigo_totp(secreto, t, 8) == esperado
        assert verifica_totp(secreto, esperado, t)


def test_token_hash_y_logout(base):
    c = cliente()
    r = c.post("/api/login", json={"username": "gerente1", "password": "ClaveGerente12345"})
    csrf = r.json()["csrf"]
    conn = connect(base)
    n = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    assert n == 1
    fila = conn.execute("SELECT token_hash FROM sessions").fetchone()[0]
    assert len(fila) == 64 and "Clave" not in open(base, "rb").read().decode("utf-8", "ignore")
    conn.close()
    r2 = c.post("/api/logout", headers={"X-CSRF-Token": csrf})
    assert r2.status_code == 200
    assert c.get("/api/me").status_code == 401


def test_rutas_api_protegidas(base):
    vistas = set()
    for rot in app.state.routers_api:
        for r in list(rot.routes):
            path = getattr(r, "path", "") or ""
            if path.startswith("/api") and path != "/api/login":
                vistas.add(path.replace("{uid}", "9999").replace("{tabla}", "facturacion_clientes"))
    assert "/api/me" in vistas and "/api/logout" in vistas
    c = cliente()
    for p in sorted(vistas):
        r = c.get(p)
        if r.status_code == 405:
            r = c.post(p, json={})
        if r.status_code == 405:
            r = c.put(p, json={})
        assert r.status_code in (401, 403), f"{p} sin proteccion: {r.status_code}"


def test_celular_bloquea_y_registra(base):
    c = cliente()
    r = c.post("/api/login", json={"username": "gerente1", "password": "ClaveGerente12345"},
               headers={"user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0)"})
    assert r.status_code == 403
    assert "celular" in r.json()["detail"].lower()
    conn = connect(base)
    n = conn.execute("SELECT COUNT(*) FROM audit_log WHERE action='acceso_denegado_movil'").fetchone()[0]
    conn.close()
    assert n >= 1


def test_bitacora_detecta_manipulacion(tmp_path, base):
    conn = connect(base)
    registra(conn, "admin", "prueba1", "x", "d1", "127.0.0.1")
    registra(conn, "admin", "prueba2", "x", "d2", "127.0.0.1")
    ok, _ = verifica(conn)
    assert ok
    conn.execute("UPDATE audit_log SET detail='cambiado' WHERE id=1")
    conn.commit()
    ok, roto = verifica(conn)
    assert not ok and roto == 1
    conn.execute("DELETE FROM audit_log WHERE id=1")
    conn.commit()
    ok, _ = verifica(conn)
    assert not ok
    conn.close()


def test_ancla_detecta_reescritura(tmp_path, base):
    conn = connect(base)
    registra(conn, "admin", "a1", "", "", "")
    assert ancla_ok(conn)
    conn.execute("DELETE FROM audit_log")
    conn.execute("INSERT INTO audit_log (ts, username, action, target, detail, ip, prev_hash, hash) VALUES ('2026-01-01T00:00:00Z','x','falso','','','', 'GENESIS','00')")
    conn.commit()
    assert not ancla_ok(conn)
    conn.close()


def test_cabeceras_y_error_sin_fugas(base):
    c = cliente()
    r = c.get("/health")
    csp = r.headers.get("Content-Security-Policy", "")
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    r2 = c.get("/api/me")
    assert r2.headers.get("Cache-Control") == "no-store"


def test_sin_sql_concatenado():
    import pathlib
    mal = []
    for f in list(pathlib.Path("app").rglob("*.py")):
        t = f.read_text(encoding="utf-8")
        for linea in t.splitlines():
            s = linea.strip()
            if s.startswith("#"):
                continue
            # peligro: f-string con WHERE y valor interpolado (los identificadores
            # tabla/pk/columnas vienen del contrato, no del usuario, y van entre comillas)
            if (".execute(" in s or ".executemany(" in s) and ("f'" in s or 'f"' in s) and "WHERE" in s:
                resto = s.split("WHERE", 1)[1]
                # {tabla}, {pk}, {marc} etc. son identificadores o listas de ?
                limpio = resto
                for var in ("{tabla}", "{pk}", "{marc}", "{act}", "{where}", "{nombre}", "{lug}", "{par}", "{c}", "{ph}", "{agg}", "{fcol}", "{grupo}", "{_ph(scope)}", "{mq}", "{mq2}"):
                    limpio = limpio.replace(var, "")
                limpio = limpio.replace('{",".join("?" for _ in todos_aut)}', "")
                if "{" in limpio:
                    mal.append(f"{f}:{s[:100]}")
            if ".execute(" in s and " + " in s and ("SELECT" in s or "INSERT" in s or "WHERE" in s):
                sin_params = s
                for var in ("+ par", "+ scope", "+ nuevos", "+ list(nuevas)"):
                    sin_params = sin_params.replace(var, "")
                if "table" not in sin_params and "lugares" not in sin_params and "params" not in sin_params and " + " in sin_params.split("?", 1)[0]:
                    mal.append(f"{f}:{s[:100]}")
    assert not mal, mal
