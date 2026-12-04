"""Pruebas de la Tarea 21: alertas por mes, programados en borrador y umbrales documentados."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ESPERADOS = {"2027-03": ["gasto_mant_suc2"], "2027-06": ["agua_luz_suben"],
             "2027-09": ["cartera_vencida_alta"],
             "2027-10": ["satisfaccion_baja_suc3", "compensaciones_altas_suc3"]}


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    import tempfile
    from app.db import connect, init_schema
    from app.security import hash_clave
    from tools.seed import aplicar_synthetic, cargar_base
    tmp = Path(tempfile.mkdtemp())
    db = tmp / "al.db"
    from app.config import settings
    settings.db_path = db
    settings.upload_dir = tmp / "uploads"
    settings.report_dir = tmp / "reports"
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("ana", hash_clave("ClaveAna1234567"), "analista", 1))
    conn.commit()
    conn.close()
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp / "q")
    aplicar_synthetic(conn)
    conn.close()
    yield tmp, db


def test_alertas_solo_en_su_mes(base):
    tmp, db = base
    from app.alertas import evaluar_mes
    from app.db import connect
    conn = connect(db)
    for m in (["2027-%02d" % i for i in range(1, 13)]):
        nuevos = evaluar_mes(conn, m, registrar=True)
        ids = sorted(x["regla"] for x in nuevos)
        assert ids == sorted(ESPERADOS.get(m, [])), (m, ids)
    conn.close()


def test_umbrales_con_motivo_y_sin_compras():
    doc = json.loads((ROOT / "app" / "kpi_rules.json").read_text(encoding="utf-8"))
    assert "alertas" in doc
    for rid, r in doc["alertas"].items():
        assert r.get("porque"), rid
        assert set(("kpi", "cond", "umbral", "sucursales")) <= set(r) or "medida" in r, rid
    assert not any("insumo" in rid for rid in doc["alertas"])
    assert not any((r.get("kpi") or "") == "gastos_insumos" for r in doc["alertas"].values())


def test_scheduler_hook_tras_carga(tmp_path, monkeypatch):
    from app.config import settings
    from app.db import connect, init_schema
    from app.security import hash_clave
    db = tmp_path / "h.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "u")
    monkeypatch.setattr(settings, "cookie_secure", False)
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw3_hash, role, mobile_allowed) VALUES (?,?,?,?)".replace("pw3_hash", "pw_hash"),
                 ("ana", hash_clave("ClaveAna1234567"), "analista", 1))
    conn.commit()
    conn.close()
    from tools.seed import cargar_base
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp_path / "q")
    conn.close()
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/login", json={"username": "ana", "password": "ClaveAna1234567"})
    csrf = r.json()["csrf"]
    data = (ROOT / "data" / "synthetic" / "mensual" / "2027-03" / "eventos_mantenimiento.csv").read_bytes()
    files = {"archivo": ("ev.csv", data, "text/csv")}
    r = c.post("/api/upload/preview", files=files, headers={"X-CSRF-Token": csrf})
    assert r.json()["can_commit"], r.json()["errors"][:2]
    r2 = c.post("/api/upload/commit", json={"preview_id": r.json()["id"], "mode": "upsert"}, headers={"X-CSRF-Token": csrf})
    assert r2.status_code == 200, r2.text
    r3 = c.get("/api/alertas")
    reglas = [a["regla"] for a in r3.json()["alertas"] if a["periodo"] == "2027-03"]
    assert "gasto_mant_suc2" in reglas, reglas


def test_programado_queda_en_borrador(base):
    tmp, db = base
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/login", json={"username": "admin", "password": "ClaveAdmin123456"})
    csrf = r.json()["csrf"]
    r = c.post("/api/informes-programados", json={"tipo": "mensual", "filtros": {"desde": "2027-01-01", "hasta": "2027-03-31"}, "frecuencia": "mensual", "hora": "00:00"}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    r2 = c.post(f"/api/informes-programados/{pid}/ejecutar", headers={"X-CSRF-Token": csrf})
    assert r2.status_code == 200, r2.text
    assert r2.json()["borradores"]
    rid = r2.json()["borradores"][0]
    r3 = c.get(f"/api/informes/{rid}")
    assert r3.json()["status"] == "borrador"
    assert r3.json()["username"] == "sistema"
    assert c.get(f"/api/informes/{rid}/exportar", params={"formato": "pdf"}).status_code == 403


def test_reglas_editables(tmp_path, monkeypatch):
    import shutil
    from app import alertas as A
    origen = ROOT / "app" / "kpi_rules.json"
    copia = tmp_path / "kpi_rules.json"
    shutil.copy(origen, copia)
    monkeypatch.setattr(A, "REGLAS_PATH", copia)
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, raise_serverceptions=False) if False else TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/login", json={"username": "admin", "password": "ClaveAdmin123456"})
    csrf = r.json()["csrf"]
    doc = json.loads(copia.read_text(encoding="utf-8"))
    doc["alertas"]["gasto_mant_suc2"]["umbral"] = 999999
    r = c.put("/api/alertas/reglas", json={"reglas": doc["alertas"]}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    assert A.reglas()["gasto_mant_suc2"]["umbral"] == 999999
