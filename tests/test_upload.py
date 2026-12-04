"""Pruebas de la Tarea 05: subida, plantillas y eventos."""
import io
import json
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import connect, init_schema
from app.main import app
from app.security import hash_clave
from tools.seed import cargar_base

ROOT = Path(__file__).resolve().parent.parent
MALOS = ROOT / "data" / "synthetic" / "malos"
MENSUAL = ROOT / "data" / "synthetic" / "mensual"


@pytest.fixture()
def base(tmp_path, monkeypatch):
    db = tmp_path / "t.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "cookie_secure", False)
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, sucursal_id, mobile_allowed) VALUES (?,?,?,?,?)",
                 ("ana", hash_clave("ClaveAna1234567"), "analista", None, 1))
    conn.commit()
    conn.close()
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp_path / "quarantine")
    conn.close()
    yield tmp_path


def login(path, usuario, clave):
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/login", json={"username": usuario, "password": clave})
    assert r.status_code == 200, r.text
    return c, r.json()["csrf"]


def previa(c, csrf, ruta_o_bytes, nombre, tabla=None):
    if isinstance(ruta_o_bytes, Path):
        data = ruta_o_bytes.read_bytes()
        nombre = ruta_o_bytes.name
    else:
        data = ruta_o_bytes
    files = {"archivo": (nombre, data, "application/octet-stream")}
    form = {}
    if tabla:
        form["tabla"] = tabla
    return c.post("/api/upload/preview", files=files, data=form, headers={"X-CSRF-Token": csrf})


def confirma(c, csrf, pid, modo="append"):
    return c.post("/api/upload/commit", json={"preview_id": pid, "mode": modo}, headers={"X-CSRF-Token": csrf})


def test_bueno_carga_y_malo_no_guarda(base):
    c, csrf = login(base, "ana", "ClaveAna1234567")
    n0 = connect(settings.db_path).execute('SELECT COUNT(*) FROM "facturacion_clientes"').fetchone()[0]
    bueno = (MALOS / "00_bueno.csv").read_bytes()
    lineas = bueno.decode("utf-8").splitlines()
    # ids nuevos para no chocar con la base (append)
    head = lineas[0]
    nuevas = []
    for i, l in enumerate(lineas[1:], start=90001):
        partes = l.split(",")
        partes[0] = str(i)
        nuevas.append(",".join(partes))
    data = ("\n".join([head] + nuevas)).encode("utf-8")
    r = previa(c, csrf, data, "bueno.csv")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["can_commit"] is True, j["errors"]
    r2 = confirma(c, csrf, j["id"], "append")
    assert r2.status_code == 200, r2.text
    n1 = connect(settings.db_path).execute('SELECT COUNT(*) FROM "facturacion_clientes"').fetchone()[0]
    assert n1 == n0 + len(nuevas)
    # archivo con 1 error no guarda nada
    r = previa(c, csrf, MALOS / "01_fecha_mala.csv", "")
    j = r.json()
    assert j["can_commit"] is False
    assert any(e["code"] == "BAD_TYPE" and e["row"] == 4 for e in j["errors"])
    r2 = confirma(c, csrf, j["id"], "append")
    assert r2.status_code == 400
    n2 = connect(settings.db_path).execute('SELECT COUNT(*) FROM "facturacion_clientes"').fetchone()[0]
    assert n2 == n1


def test_exe_y_11mb_rechazados(base):
    c, csrf = login(base, "ana", "ClaveAna1234567")
    r = previa(c, csrf, b"MZ" + b"\x00" * 100, "factura.xlsx")
    assert r.json()["can_commit"] is False
    assert any(e["code"] == "NOT_A_SPREADSHEET" for e in r.json()["errors"])
    grande = b"a,b,c\n" + b"1,2,3\n" * (11 * 1024 * 1024 // 6)
    files = {"archivo": ("grande.csv", grande, "text/csv")}
    r = c.post("/api/upload/preview", files=files, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 413


def test_deshacer_devuelve_conteo(base):
    c, csrf = login(base, "ana", "ClaveAna1234567")
    n0 = connect(settings.db_path).execute('SELECT COUNT(*) FROM "compras_insumos"').fetchone()[0]
    bueno = (MENSUAL / "2027-01" / "compras_insumos.csv").read_bytes()
    lineas = bueno.decode("utf-8").splitlines()
    head = lineas[0]
    nuevas = []
    for i, l in enumerate(lineas[1:], start=80001):
        p = l.split(",")
        p[0] = str(i)
        nuevas.append(",".join(p))
    r = previa(c, csrf, ("\n".join([head] + nuevas)).encode(), "compras.csv")
    uid = confirma(c, csrf, r.json()["id"], "append").json()["upload_id"]
    n1 = connect(settings.db_path).execute('SELECT COUNT(*) FROM "compras_insumos"').fetchone()[0]
    assert n1 == n0 + len(nuevas)
    r3 = c.post(f"/api/upload/undo/{uid}", headers={"X-CSRF-Token": csrf})
    assert r3.status_code == 200
    assert "deshecha" in r3.json()["mensaje"].lower()
    n2 = connect(settings.db_path).execute('SELECT COUNT(*) FROM "compras_insumos"').fetchone()[0]
    assert n2 == n0


def test_plantilla_roundtrip(base):
    c, csrf = login(base, "ana", "ClaveAna1234567")
    r = c.get("/api/upload/template/facturacion_clientes")
    assert r.status_code == 200
    assert "spreadsheet" in r.headers["content-type"]
    r2 = previa(c, csrf, r.content, "plantilla_facturacion_clientes.xlsx")
    j = r2.json()
    assert j["table"] == "facturacion_clientes", j
    assert j["total_errors"] == 0, j["errors"]


def test_malos_esperado_por_api(base):
    c, csrf = login(base, "ana", "ClaveAna1234567")
    esperado = json.loads((MALOS / "esperado.json").read_text(encoding="utf-8"))
    for caso in esperado:
        data = (MALOS / caso["file"]).read_bytes()
        files = {"archivo": (caso["file"], data, "application/octet-stream")}
        r = c.post("/api/upload/preview", files=files, headers={"X-CSRF-Token": csrf})
        assert r.status_code == 200, caso["file"]
        j = r.json()
        for esp in caso.get("errors", []):
            assert any(e["code"] == esp["code"] and (esp.get("row") is None or e.get("row") == esp["row"])
                       and (esp.get("column") is None or e.get("column") == esp["column"]) for e in j["errors"]), \
                f'{caso["file"]}: falta {esp} en {j["errors"]}'
        for esp in caso.get("warnings", []):
            assert any(a["code"] == esp["code"] for a in j["warnings"]), f'{caso["file"]}: falta {esp}'
        assert (j["total_errors"] == 0) == caso["can_commit"], caso["file"]
    c9 = next(x for x in esperado if x["file"].startswith("09_"))
    assert any(w["code"] == "IVA_TARIFA" for w in c9["warnings"])


def test_mensual_upsert_totales(base):
    c, csrf = login(base, "ana", "ClaveAna1234567")
    for carpeta in sorted(MENSUAL.iterdir()):
        for f in sorted(carpeta.glob("*.csv")):
            r = previa(c, csrf, f, "")
            j = r.json()
            assert j["can_commit"], f'{carpeta.name}/{f.name}: {j["errors"][:2]}'
            r2 = confirma(c, csrf, j["id"], "upsert")
            assert r2.status_code == 200, f'{carpeta.name}/{f.name}: {r2.text}'
    conn = connect(settings.db_path)
    assert conn.execute('SELECT COUNT(*) FROM "facturacion_clientes"').fetchone()[0] == 521
    assert conn.execute('SELECT COUNT(*) FROM "asistencia_personal"').fetchone()[0] == 11363
    conn.close()


def test_sse_recibe_aviso(base):
    import asyncio
    import time
    from app.upload_routes import COLAS
    c, csrf = login(base, "ana", "ClaveAna1234567")
    # transporte: el endpoint exige login y habla SSE
    anon = TestClient(app, raise_server_exceptions=False)
    assert anon.get("/api/events").status_code in (401, 403)
    # difusion: una cola suscrita recibe el aviso al confirmar una carga
    q: asyncio.Queue = asyncio.Queue()
    COLAS.append(q)
    try:
        bueno = (MALOS / "00_bueno.csv").read_bytes()
        head, *resto = bueno.decode("utf-8").splitlines()
        nuevas = []
        for i, l in enumerate(resto, start=91001):
            p = l.split(",")
            p[0] = str(i)
            nuevas.append(",".join(p))
        r = previa(c, csrf, ("\n".join([head] + nuevas)).encode(), "x.csv")
        assert r.status_code == 200, r.text
        assert r.json()["can_commit"], r.json()["errors"][:2]
        r2 = confirma(c, csrf, r.json()["id"], "upsert")
        assert r2.status_code == 200, r2.text
        ini = time.time()
        msg = None
        while time.time() - ini < 10:
            try:
                msg = q.get_nowait()
                break
            except asyncio.QueueEmpty:
                time.sleep(0.1)
        assert msg and msg.get("tipo") == "datos_actualizados", msg
    finally:
        if q in COLAS:
            COLAS.remove(q)
