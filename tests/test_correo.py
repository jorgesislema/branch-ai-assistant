"""Pruebas de la Tarea 20: envio con aprobacion y lista blanca (SMTP falso)."""
import io
import json
import smtplib
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from app import ai_gateway as G


class FalsoIA:
    def __init__(self, texto):
        self.texto = texto
        falso = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                self.rfile.read(n)
                buf = json.dumps({"choices": [{"message": {"content": falso.texto}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(buf)))
                self.end_headers()
                self.wfile.write(buf)

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.srv.server_port}"

    def cierra(self):
        self.srv.shutdown()


class FalsoSMTP:
    enviados = []

    def __init__(self, host, port, timeout=30):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self):
        FalsoSMTP.tls = True

    def login(self, u, p):
        FalsoSMTP.cred = (u, "***")

    def send_message(self, msg):
        FalsoSMTP.enviados.append(msg)


@pytest.fixture()
def base(tmp_path, monkeypatch):
    from app.config import settings
    db = tmp_path / "m.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "report_dir", tmp_path / "reports")
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "ai_enabled", True)
    monkeypatch.setattr(settings, "ai_api_key", "x")
    monkeypatch.setattr(settings, "ai_model", "test-modelo")
    monkeypatch.setattr(settings, "cookie_secure", False)
    monkeypatch.setattr(settings, "smtp_host", "smtp.falso")
    monkeypatch.setattr(settings, "smtp_port", 587)
    monkeypatch.setattr(settings, "smtp_user", "u")
    monkeypatch.setattr(settings, "smtp_password", "p")
    monkeypatch.setattr(settings, "smtp_from", "noreply@miempresa.ec")
    monkeypatch.setattr(settings, "smtp_allowed_domains", "miempresa.ec")
    reg = tmp_path / "reg.json"
    reg.write_text(json.dumps({"sistemas": [{"modelo": "test-modelo", "proposito": "t", "proveedor": "f",
                                             "datos_que_usa": "a", "riesgo": "bajo",
                                             "responsable_humano": "t", "ultima_revision": "2026-12-04"}],
                               "modelos_permitidos": []}), encoding="utf-8")
    monkeypatch.setattr(G, "AI_REGISTER_PATH", reg)
    monkeypatch.setattr(smtplib, "SMTP", FalsoSMTP)
    FalsoSMTP.enviados = []
    from app.db import connect, init_schema
    from app.security import hash_clave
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
    falso = FalsoIA("Resumen listo.")
    monkeypatch.setattr(settings, "ai_base_url", falso.url)
    yield tmp_path, falso
    falso.cierra()


def login(usuario="admin", clave="ClaveAdmin123456"):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/login", json={"username": usuario, "password": clave})
    assert r.status_code == 200, r.text
    return c, r.json()["csrf"]


def _aprobado(c, csrf):
    r = c.post("/api/informes", json={"tipo": "mensual", "titulo": "T", "filtros": {"desde": "2027-01-01", "hasta": "2027-03-31"}}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    rid = r.json()["id"]
    c2, csrf2 = login("gerente1", "ClaveGerente12345")
    assert c2.post(f"/api/informes/{rid}/aprobar", headers={"X-CSRF-Token": csrf2}).status_code == 200
    for fmt in ("pdf", "xlsx"):
        assert c.get(f"/api/informes/{rid}/exportar", params={"formato": fmt}).status_code == 200
    return rid, c2, csrf2


def test_dominio_no_permitido(base):
    c, csrf = login()
    rid, c2, csrf2 = _aprobado(c, csrf)
    r = c2.post(f"/api/informes/{rid}/enviar/vista-previa", json={"destinatarios": ["a@otro.com"]}, headers={"X-CSRF-Token": csrf2})
    assert r.status_code == 200
    assert r.json()["error_destinatarios"] and "no permitido" in r.json()["error_destinatarios"].lower()
    r2 = c2.post(f"/api/informes/{rid}/enviar/confirmar", json={"destinatarios": ["a@otro.com"]}, headers={"X-CSRF-Token": csrf2})
    assert r2.status_code == 400


def test_borrador_no_se_envia(base):
    c, csrf = login()
    r = c.post("/api/informes", json={"tipo": "mensual", "titulo": "B", "filtros": {}}, headers={"X-CSRF-Token": csrf})
    rid = r.json()["id"]
    assert c.post(f"/api/informes/{rid}/enviar/vista-previa", json={"destinatarios": ["a@miempresa.ec"]}, headers={"X-CSRF-Token": csrf}).status_code == 403


def test_envio_y_hash_adjunto(base, tmp_path):
    import hashlib
    c, csrf = login()
    rid, c2, csrf2 = _aprobado(c, csrf)
    r = c2.post(f"/api/informes/{rid}/enviar/vista-previa", json={"destinatarios": ["jefe@miempresa.ec"]}, headers={"X-CSRF-Token": csrf2})
    j = r.json()
    assert j["puede"] is True and j["total_bytes"] > 0
    r2 = c2.post(f"/api/informes/{rid}/enviar/confirmar", json={"destinatarios": ["jefe@miempresa.ec"]}, headers={"X-CSRF-Token": csrf2})
    assert r2.status_code == 200, r2.text
    assert len(FalsoSMTP.enviados) == 1
    msg = FalsoSMTP.enviados[0]
    assert "jefe@miempresa.ec" in msg["To"]
    assert "Branch AI Assistant" in msg["Subject"]
    adjuntos = list(msg.iter_attachments())
    assert adjuntos
    for a in adjuntos:
        ruta = tmp_path / "reports" / f"REP-{rid:05d}" / a.get_filename()
        assert ruta.exists()
        assert hashlib.sha256(a.get_content()).hexdigest() == hashlib.sha256(ruta.read_bytes()).hexdigest()
    from app.db import connect as _cx
    from app.config import settings as _s
    conn = _cx(_s.db_path)
    fila = conn.execute("SELECT status, recipients FROM report_log WHERE id=?", (rid,)).fetchone()
    assert fila["status"] == "enviado" and "jefe@miempresa.ec" in fila["recipients"]
    aud = conn.execute("SELECT detail FROM audit_log WHERE action='informe_enviado' ORDER BY id DESC LIMIT 1").fetchone()
    assert aud and "jefe@miempresa.ec" in aud["detail"]
    conn.close()


def test_sin_smtp_configurado(base, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "smtp_host", "")
    c, csrf = login()
    r = c.post("/api/informes", json={"tipo": "mensual", "titulo": "S", "filtros": {}}, headers={"X-CSRF-Token": csrf})
    rid = r.json()["id"]
    c2, csrf2 = login("gerente1", "ClaveGerente12345")
    c2.post(f"/api/informes/{rid}/aprobar", headers={"X-CSRF-Token": csrf2})
    r2 = c2.post(f"/api/informes/{rid}/enviar/vista-previa", json={"destinatarios": ["a@miempresa.ec"]}, headers={"X-CSRF-Token": csrf2})
    assert r2.json()["motivo"] == "Configura el correo primero"
