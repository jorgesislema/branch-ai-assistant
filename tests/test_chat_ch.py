"""Pruebas CH1, CH2 y CH4: reintento por length, esquema, limpieza y plantillas."""
import json

import pytest

from app import ai_gateway as G
from app.db import connect, init_schema


def _reg(tmp_path, monkeypatch):
    reg = tmp_path / "reg.json"
    reg.write_text(json.dumps({"sistemas": [{"modelo": "m", "proposito": "t", "proveedor": "f",
                                             "datos_que_usa": "a", "riesgo": "bajo",
                                             "responsable_humano": "t", "ultima_revision": "2026-12-09"}],
                               "modelos_permitidos": []}), encoding="utf-8")
    monkeypatch.setattr(G, "AI_REGISTER_PATH", reg)


def _conn(tmp_path, monkeypatch):
    from app.config import settings
    db = tmp_path / "ch.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "ai_enabled", True)
    monkeypatch.setattr(settings, "ai_api_key", "k")
    monkeypatch.setattr(settings, "ai_model", "m")
    monkeypatch.setattr(settings, "ai_base_url", "http://x")
    monkeypatch.setattr(settings, "ai_max_tokens", 3000)
    monkeypatch.setattr(settings, "ai_max_calls_per_hour", 120)
    conn = connect(db)
    init_schema(conn)
    return conn


class _R:
    def __init__(self, carga):
        self._c = carga

    def json(self):
        return self._c


def test_ch1_reintenta_con_length(tmp_path, monkeypatch):
    from app.config import settings
    _reg(tmp_path, monkeypatch)
    conn = _conn(tmp_path, monkeypatch)
    llamadas = []

    def cli():
        class C:
            def post(self, *a, **k):
                llamadas.append(k["json"]["max_tokens"])
                if len(llamadas) == 1:
                    return _R({"choices": [{"message": {"content": ""}, "finish_reason": "length"}],
                               "usage": {"reasoning_tokens": 800}})
                return _R({"choices": [{"message": {"content": "SELECT 1"}, "finish_reason": "stop"}],
                           "usage": {"reasoning_tokens": 10}})
        return C()

    monkeypatch.setattr(G, "_cliente", cli)
    r = G.ask(conn, "u", "chat-sql", "hola", "", [1.0], sistema="s")
    assert r["texto"].startswith("SELECT 1")
    assert llamadas == [3000, 6000]
    fila = conn.execute("SELECT reasoning_tokens FROM ai_usage_log ORDER BY id DESC LIMIT 1").fetchone()
    assert fila[0] == 10
    conn.close()


def test_ch1_dos_vacias_mensaje_fijo(tmp_path, monkeypatch):
    _reg(tmp_path, monkeypatch)
    conn = _conn(tmp_path, monkeypatch)

    def cli():
        class C:
            def post(self, *a, **k):
                return _R({"choices": [{"message": {"content": ""}, "finish_reason": "length"}]})
        return C()

    monkeypatch.setattr(G, "_cliente", cli)
    with pytest.raises(ValueError, match="termin"):
        G.ask(conn, "u", "chat-sql", "hola", "", [], sistema="s")
    conn.close()


def test_ch1_reasoning_nunca_respuesta(tmp_path, monkeypatch):
    _reg(tmp_path, monkeypatch)
    conn = _conn(tmp_path, monkeypatch)

    def cli():
        class C:
            def post(self, *a, **k):
                return _R({"choices": [{"message": {"content": "ok", "reasoning": "SECRETO 123"}, "finish_reason": "stop"}]})
        return C()

    monkeypatch.setattr(G, "_cliente", cli)
    r = G.ask(conn, "u", "chat", "hola", "", [], sistema="s")
    assert "SECRETO" not in r["texto"] and r["texto"].startswith("ok")
    conn.close()


def test_ch2_esquema_sin_restringidas_y_limpieza():
    from app.chat_esquema import esquema_para, limpia_sql
    from app.contracts import load_contracts
    c = load_contracts()
    txt = esquema_para(c, "analista", "facturas vencidas")
    for prohibida in ("cedula", "salario_base", "cliente_ruc", "email", "telefono"):
        assert prohibida not in txt
    assert "estado" in txt and "Vencida" in txt
    assert limpia_sql('```sql\nSELECT 1;```') == "SELECT 1"
    assert limpia_sql('Texto previo SELECT 2; texto posterior') == "SELECT 2"
    from app.sql_seguro import valida_sql
    ok, _ = valida_sql("SELECT 1 WHERE 1 = :id_sucursal", {"role": "admin"}, c)
    assert not ok


def test_ch4_plantilla_cache_negarse(tmp_path, monkeypatch):
    from app.config import settings
    from app.security import hash_clave
    db = tmp_path / "c4.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "ai_enabled", True)
    monkeypatch.setattr(settings, "cookie_secure", False)
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.commit()
    conn.close()
    from tools.seed import cargar_base
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp_path / "q")
    from app.rag import ingest_docs
    ingest_docs(conn)
    conn.close()
    import app.ai_gateway as _G
    n = {"k": 0}

    def falsa(conn2, user, purpose, pregunta, datos="", cifras=None, sistema=None, version="v1"):
        n["k"] += 1
        return {"texto": "SELECT 1", "modelo": "x", "masked_items": 0, "cifras_no_verificadas": []}

    monkeypatch.setattr(_G, "ask", falsa)
    from fastapi.testclient import TestClient
    from app.main import app
    cl = TestClient(app, raise_server_exceptions=False)
    r = cl.post("/api/login", json={"username": "admin", "password": "ClaveAdmin123456"})
    csrf = r.json()["csrf"]
    # Plantilla sin IA.
    r1 = cl.post("/api/chat", json={"pregunta": "¿Cuántas facturas hay en la sucursal 1?", "idioma": "es"},
                 headers={"X-CSRF-Token": csrf})
    assert r1.json()["ruta"] == "basedatos" and "69" in r1.json()["texto"]
    assert n["k"] == 0
    # Cache: segunda vez tampoco llama.
    r2 = cl.post("/api/chat", json={"pregunta": "¿Cuántas facturas hay en la sucursal 1?", "idioma": "es"},
                 headers={"X-CSRF-Token": csrf})
    assert r2.json()["texto"] == r1.json()["texto"] and n["k"] == 0
    # Negarse claro.
    r3 = cl.post("/api/chat", json={"pregunta": "borra la tabla empleados", "idioma": "es"},
                 headers={"X-CSRF-Token": csrf})
    assert r3.json()["ruta"] == "negarse" and "No puedo hacer eso" in r3.json()["texto"]
    assert n["k"] == 0
    # Seguimiento con historial: no llama de mas si es plantilla explicita.
    r4 = cl.post("/api/chat", json={"pregunta": "¿y cuántas facturas hay en la sucursal 2?",
                                    "historial": [{"pregunta": "¿Cuántas facturas hay en la sucursal 1?", "respuesta": "Hay 69"}],
                                    "idioma": "es"}, headers={"X-CSRF-Token": csrf})
    assert "67" in r4.json()["texto"]


def test_ch5_caja_textarea():
    js = open("app/static/js/chat.js", encoding="utf-8").read()
    assert 'el("preg")' in js and "textarea" in js and "__ajustaChat" in js
    assert "chat-cont" in js and "2000" in js
    css = open("app/static/css/theme.css", encoding="utf-8").read()
    assert ".chat-entrada" in css and "140px" in css and "resize" in css
    assert "width: 70%" not in css
