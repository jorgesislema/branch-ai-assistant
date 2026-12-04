"""Pruebas de la Tarea 18: informe con IA falsa, aprobacion y hash de hechos."""
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from app import ai_gateway as G


class Falso:
    def __init__(self, texto):
        self.texto = texto
        self.cuerpos = []
        falso = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                falso.cuerpos.append(self.rfile.read(n).decode("utf-8"))
                buf = json.dumps({"choices": [{"message": {"content": falso.texto}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(buf)))
                self.end_headers()
                self.wfile.write(buf)

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.hilo = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.hilo.start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.srv.server_port}"

    def cierra(self):
        self.srv.shutdown()
        self.hilo.join()


@pytest.fixture()
def base(tmp_path, monkeypatch):
    from app.config import settings
    db = tmp_path / "i.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "report_dir", tmp_path / "reports")
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "ai_enabled", True)
    monkeypatch.setattr(settings, "ai_api_key", "x")
    monkeypatch.setattr(settings, "ai_model", "test-modelo")
    monkeypatch.setattr(settings, "cookie_secure", False)
    reg = tmp_path / "reg.json"
    reg.write_text(json.dumps({"sistemas": [{"modelo": "test-modelo", "proposito": "t", "proveedor": "f",
                                             "datos_que_usa": "a", "riesgo": "bajo",
                                             "responsable_humano": "t", "ultima_revision": "2026-12-04"}],
                               "modelos_permitidos": []}), encoding="utf-8")
    monkeypatch.setattr(G, "AI_REGISTER_PATH", reg)
    from app.db import connect, init_schema
    from app.security import hash_clave
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("ana", hash_clave("ClaveAna1234567"), "analista", 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, sucursal_id, mobile_allowed) VALUES (?,?,?,?,?)",
                 ("gerente1", hash_clave("ClaveGerente12345"), "gerente", 1, 1))
    conn.commit()
    conn.close()
    from tools.seed import cargar_base
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp_path / "q")
    conn.close()
    falso = Falso("Resumen: todo bien. El total es 50 y también 424242.")
    monkeypatch.setattr(settings, "ai_base_url", falso.url)
    yield tmp_path, falso
    falso.cierra()


def login(usuario, clave):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/login", json={"username": usuario, "password": clave})
    assert r.status_code == 200, r.text
    return c, r.json()["csrf"]


def test_borrador_hash_y_graficos(base):
    tmp, falso = base
    c, csrf = login("ana", "ClaveAna1234567")
    r = c.post("/api/informes", json={"tipo": "mensual", "titulo": "T1", "filtros": {"desde": "2027-01-01", "hasta": "2027-03-31"}}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    rid = r.json()["id"]
    d = c.get(f"/api/informes/{rid}").json()
    assert d["status"] == "borrador"
    from app.informes import huella
    paquete = json.loads((tmp / "reports" / f"REP-{rid:05d}" / "paquete.json").read_text(encoding="utf-8"))
    assert d["hechos_sha"] == huella(paquete)
    assert (tmp / "reports" / f"REP-{rid:05d}" / "ingresos.png").exists()
    assert "424242" not in d["texto"] or "cifra no verificada" in d["texto"]


def test_sin_aprobacion_no_exporta_y_analista_no_aprueba(base):
    c, csrf = login("ana", "ClaveAna1234567")
    r = c.post("/api/informes", json={"tipo": "auditoria", "titulo": "T2", "filtros": {}}, headers={"X-CSRF-Token": csrf})
    rid = r.json()["id"]
    assert c.get(f"/api/informes/{rid}/exportar").status_code == 403
    r2 = c.post(f"/api/informes/{rid}/aprobar", headers={"X-CSRF-Token": csrf})
    assert r2.status_code == 403
    c2, csrf2 = login("gerente1", "ClaveGerente12345")
    r3 = c2.post(f"/api/informes/{rid}/aprobar", headers={"X-CSRF-Token": csrf2})
    assert r3.status_code == 200, r3.text
    assert c2.get(f"/api/informes/{rid}/exportar").status_code == 200
    d = c2.get(f"/api/informes/{rid}").json()
    assert d["status"] == "aprobado" and d["approved_by"] == "gerente1"


def test_regenerar_y_editar(base):
    c, csrf = login("admin", "ClaveAdmin123456")
    r = c.post("/api/informes", json={"tipo": "carga", "titulo": "T3", "filtros": {}}, headers={"X-CSRF-Token": csrf})
    rid = r.json()["id"]
    r2 = c.post(f"/api/informes/{rid}/regenerar", headers={"X-CSRF-Token": csrf})
    assert r2.status_code == 200
    r3 = c.put(f"/api/informes/{rid}", json={"texto": "Editado a mano."}, headers={"X-CSRF-Token": csrf})
    assert r3.status_code == 200
    assert c.get(f"/api/informes/{rid}").json()["texto"] == "Editado a mano."
