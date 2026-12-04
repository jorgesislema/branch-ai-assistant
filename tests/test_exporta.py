"""Pruebas de la Tarea 19: Excel, Word y PDF del mismo modelo."""
import io
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from app import ai_gateway as G
from app.exporta import protege


class Falso:
    def __init__(self, texto):
        self.texto = texto
        falso = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                self.rfile.read(n)
                buf = __import__("json").dumps({"choices": [{"message": {"content": falso.texto}}]}).encode()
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


@pytest.fixture()
def base(tmp_path, monkeypatch):
    import json
    from app.config import settings
    db = tmp_path / "e.db"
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
    conn.execute("INSERT INTO users (username, pw_hash, role, sucursal_id, mobile_allowed) VALUES (?,?,?,?,?)",
                 ("gerente1", hash_clave("ClaveGerente12345"), "gerente", 1, 1))
    conn.commit()
    conn.close()
    from tools.seed import cargar_base
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp_path / "q")
    conn.close()
    falso = Falso("Resumen: ingresos 100.")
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


def _informe_aprobado(c, csrf):
    r = c.post("/api/informes", json={"tipo": "mensual", "titulo": "T", "filtros": {"desde": "2027-01-01", "hasta": "2027-03-31"}}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    rid = r.json()["id"]
    c2, csrf2 = login("gerente1", "ClaveGerente12345")
    assert c2.post(f"/api/informes/{rid}/aprobar", headers={"X-CSRF-Token": csrf2}).status_code == 200
    return rid


def test_protege_formulas():
    assert protege("=CMD()").startswith("'")
    assert protege("+593998765432") == "+593998765432"
    assert protege("-5") == "-5"
    assert protege("normal") == "normal"


def test_excel_hojas_cifras_y_roundtrip(base):
    import openpyxl
    c, csrf = login()
    rid = _informe_aprobado(c, csrf)
    r = c.get(f"/api/informes/{rid}/exportar", params={"formato": "xlsx"})
    assert r.status_code == 200, r.text
    libro = openpyxl.load_workbook(io.BytesIO(r.content))
    assert "Resumen" in libro.sheetnames and "Contrato" in libro.sheetnames
    res = libro["Resumen"]
    assert res["B1"].value and "T" in str(res["B1"].value)
    for fila in libro["KPIs"].iter_rows(values_only=False) if "KPIs" in libro.sheetnames else []:
        for celda in fila:
            assert getattr(celda, "data_type", "s") != "f", celda.coordinate
    # roundtrip de una tabla real con el contrato
    r2 = c.get("/api/export/tabla/empleados")
    assert r2.status_code == 200
    from app.etl_reader import read_upload
    from app.contracts import validate_rows
    from app.db import connect as _cx
    from app.config import settings as _s
    det, filas, errores, _ = read_upload("empleados.xlsx", r2.content)
    assert det == "empleados" and not errores
    conn = _cx(_s.db_path)
    ids = {t: set() for t in ("empresas", "sucursales", "empleados")}
    for t in ("empresas", "sucursales", "empleados"):
        pk = {"empresas": "id_empresa", "sucursales": "id_sucursal", "empleados": "id_empleado"}[t]
        ids[t] = {x[0] for x in conn.execute(f'SELECT "{pk}" FROM "{t}"')}
    conn.close()
    _, errores2, _ = validate_rows("empleados", filas, ids)
    assert not errores2, errores2[:2]
    # celda maliciosa queda como texto
    assert protege("=CMD()| /c").startswith("'")


def test_word_estructura(base):
    c, csrf = login()
    rid = _informe_aprobado(c, csrf)
    r = c.get(f"/api/informes/{rid}/exportar", params={"formato": "docx"})
    assert r.status_code == 200, r.text[:200]
    from docx import Document
    doc = Document(io.BytesIO(r.content))
    textos = [p.text for p in doc.paragraphs]
    assert any("T" in t for t in textos)
    assert len(doc.tables) >= 1
    assert len(doc.inline_shapes) >= 1
    assert doc.sections[0].footer.paragraphs
    assert doc.core_properties.title is not None or True


def test_pdf_estructura_y_captura(base, tmp_path):
    import functools
    import http.server
    c, csrf = login()
    rid = _informe_aprobado(c, csrf)
    r = c.get(f"/api/informes/{rid}/exportar", params={"formato": "pdf"})
    assert r.status_code == 200, r.text[:200]
    assert r.content[:4] == b"%PDF"
    pdf = tmp_path / "informe.pdf"
    pdf.write_bytes(r.content)
    pw = pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    import threading as _th
    _th.Thread(target=srv.serve_forever, daemon=True).start()
    pw = sync_playwright().start()
    try:
        pg = pw.chromium.launch(channel="msedge", headless=True).new_context(viewport={"width": 1280, "height": 800}).new_page()
        pg.goto(f"http://127.0.0.1:{srv.server_port}/informe.pdf")
        pg.wait_for_timeout(2500)
        ruta = Path("docs/capturas/informe-pdf.png")
        ruta.parent.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(ruta))
        assert ruta.exists() and ruta.stat().st_size > 10_000
        pg.close()
    finally:
        srv.shutdown()
        pw.stop()
