"""Pruebas de la Tarea A3: rutas del chat, contexto de pantalla y salida segura."""
import json

import pytest

from app.config import settings
from app.db import connect, init_schema
from app.security import hash_clave


@pytest.fixture()
def base(tmp_path, monkeypatch):
    db = tmp_path / "a3.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "ai_enabled", False)
    monkeypatch.setattr(settings, "cookie_secure", False)
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.commit()
    conn.close()
    from tools.seed import cargar_base
    from app.rag import ingest_docs
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp_path / "q")
    n = ingest_docs(conn)
    assert n > 0
    conn.close()
    return tmp_path


def login(usuario="admin", clave="ClaveAdmin123456"):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/login", json={"username": usuario, "password": clave})
    assert r.status_code == 200, r.text
    return c, r.json()["csrf"]


def post(c, csrf, cuerpo):
    return c.post("/api/chat", json=cuerpo, headers={"X-CSRF-Token": csrf})


def test_manual_responde_y_cita_fuente(base):
    c, csrf = login()
    r = post(c, csrf, {"pregunta": "¿Cómo se factura un servicio?", "idioma": "es"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ruta"] == "manual"
    assert "Facturaci" in (j["fuente"] or "")
    assert len(j["texto"]) > 50


def test_pantalla_usa_contexto_ventas(base):
    c, csrf = login()
    ctx = {"pantalla": "ventas", "titulo": "Ventas",
           "filtros": {"suc": "", "desde": "2026-01", "hasta": "2026-12"},
           "kpis": {"ingresos_subtotal": 100.0}, "graficos": ["Ingresos por servicio"]}
    r = post(c, csrf, {"pregunta": "Explícame este gráfico", "contexto": ctx,
                       "kpis_visibles": ctx["kpis"], "idioma": "es"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ruta"] == "pantalla"
    assert "100" in j["texto"]


def test_sin_datos_trae_3_sugerencias(base):
    c, csrf = login()
    r = post(c, csrf, {"pregunta": "¿zzqx jjj sin sentido?", "idioma": "es"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ruta"] == "ninguna"
    assert j["texto"] == "No tengo datos para responder eso"
    assert isinstance(j.get("sugerencias"), list) and len(j["sugerencias"]) == 3, j
    assert all("?" in s for s in j["sugerencias"]), j["sugerencias"]


def test_sql_validado_con_ia_falsa(base, monkeypatch):
    import app.ai_gateway as G
    llamadas = []

    def falsa(conn, user, purpose, pregunta, datos="", cifras=None, sistema=None, version="v1"):
        llamadas.append(purpose)
        if purpose == "chat-sql":
            return {"texto": "SELECT numero_factura, total FROM facturacion_clientes WHERE total > 100",
                    "modelo": "falso", "masked_items": 0, "cifras_no_verificadas": []}
        return {"texto": "Hay facturas por ese total.", "modelo": "falso",
                "masked_items": 0, "cifras_no_verificadas": []}

    monkeypatch.setattr(G, "ask", falsa)
    monkeypatch.setattr(settings, "ai_enabled", True)
    c, csrf = login()
    # CH4: "¿Cuántas facturas hay en la sucursal 1?" va por plantilla sin IA.
    # Se usa una pregunta fuera de plantillas para probar el SQL de la IA.
    r = post(c, csrf, {"pregunta": "lista facturas con total mayor a 100", "idioma": "es"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ruta"] == "basedatos"
    assert "SELECT numero_factura" in (j["sql"] or "")
    assert j["filas"] and j["fuente"] == "Consulta a la base de datos"
    assert "chat-sql" in llamadas and "chat" in llamadas


def test_sql_invalido_dice_no_permitida(base, monkeypatch):
    import app.ai_gateway as G

    def falsa(conn, user, purpose, pregunta, datos="", cifras=None, sistema=None, version="v1"):
        return {"texto": "DROP TABLE facturacion_clientes", "modelo": "falso",
                "masked_items": 0, "cifras_no_verificadas": []}

    monkeypatch.setattr(G, "ask", falsa)
    monkeypatch.setattr(settings, "ai_enabled", True)
    c, csrf = login()
    r = post(c, csrf, {"pregunta": "dame el drop de la tabla xyz", "idioma": "es"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ruta"] == "basedatos"
    assert j["texto"] == "Esa consulta no está permitida"
    assert j["sql"] is None


def test_cifra_de_la_pregunta_no_se_marca(base, monkeypatch):
    from app import ai_gateway as G

    class Resp:
        def json(self):
            return {"choices": [{"message": {"content": "La sucursal 1 tiene 69 facturas."}}]}

    class Cli:
        def post(self, *a, **k):
            return Resp()

    monkeypatch.setattr(G, "_cliente", lambda: Cli())
    monkeypatch.setattr(settings, "ai_enabled", True)
    monkeypatch.setattr(settings, "ai_model", "m")
    monkeypatch.setattr(settings, "ai_base_url", "http://x")
    monkeypatch.setattr(settings, "ai_api_key", "k")
    import json as _j
    reg = {"sistemas": [{"modelo": "m", "proposito": "t", "proveedor": "f",
                         "datos_que_usa": "a", "riesgo": "bajo",
                         "responsable_humano": "t", "ultima_revision": "2026-12-04"}],
           "modelos_permitidos": []}
    import tempfile
    from pathlib import Path
    p = Path(tempfile.mkdtemp()) / "r.json"
    p.write_text(_j.dumps(reg), encoding="utf-8")
    monkeypatch.setattr(G, "AI_REGISTER_PATH", p)
    conn = connect(settings.db_path)
    try:
        r = G.ask(conn, "admin", "chat", "¿Cuántas facturas hay en la sucursal 1?", "",
                  cifras=[69.0], sistema="s", version="v1")
    finally:
        conn.close()
    assert r["cifras_no_verificadas"] == []


def test_chat_sin_innerhtml():
    """Nada del usuario, la IA, un manual o el SQL pasa por innerHTML (XSS)."""
    from pathlib import Path
    js = (Path(__file__).resolve().parent.parent / "app" / "static" / "js" / "chat.js").read_text(encoding="utf-8")
    lineas = [l for l in js.splitlines() if l.strip() and not l.strip().startswith("//")]
    assert not any("innerHTML" in l for l in lineas)


def test_chat_historial_por_usuario_en_session():
    """Historial en sessionStorage con clave por usuario; nunca en localStorage."""
    from pathlib import Path
    js = (Path(__file__).resolve().parent.parent / "app" / "static" / "js" / "chat.js").read_text(encoding="utf-8")
    assert "chat_hist_" in js
    assert "localStorage" not in js
    shell = (Path(__file__).resolve().parent.parent / "app" / "static" / "js" / "shell.js").read_text(encoding="utf-8")
    assert "sessionStorage.clear()" in shell
