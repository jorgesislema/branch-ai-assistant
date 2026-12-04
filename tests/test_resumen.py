"""Pruebas de la Tarea 10: resumen ejecutivo con datos reales del API."""
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def serv():
    import tempfile
    from app.db import connect, init_schema
    from app.security import hash_clave
    from tools.seed import aplicar_synthetic, cargar_base
    tmp = Path(tempfile.mkdtemp())
    db = tmp / "r.db"
    from app.config import settings
    settings.db_path = db
    settings.upload_dir = tmp / "uploads"
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, sucursal_id, mobile_allowed) VALUES (?,?,?,?,?)",
                 ("gerente1", hash_clave("ClaveGerente12345"), "gerente", 1, 1))
    conn.commit()
    conn.close()
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp / "q")
    aplicar_synthetic(conn)
    conn.close()
    import os
    env = dict(os.environ, DB_PATH=str(db), UPLOAD_DIR=str(tmp / "uploads"))
    proc = subprocess.Popen(["python", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                             "--port", "8135"], cwd=str(ROOT), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        import urllib.request
        for _ in range(40):
            try:
                urllib.request.urlopen("http://127.0.0.1:8135/health", timeout=2)
                break
            except Exception:
                time.sleep(1)
        yield "http://127.0.0.1:8135"
    finally:
        proc.terminate()



def espera_valor(pg, kid, esperado=None, timeout=30):
    import time as _t
    ini = _t.time()
    while _t.time() - ini < timeout:
        v = pg.get_attribute(f'#kpi-{kid}', 'data-valor')
        if v not in (None, ''):
            if esperado is None:
                return v
            try:
                if abs(float(v) - float(esperado)) < 0.011:
                    return v
            except (ValueError, TypeError):
                if v == esperado:
                    return v
        _t.sleep(0.5)
    raise AssertionError(f'sin valor para {kid}: ' + repr(pg.get_attribute(f'#kpi-{kid}', 'data-valor')))


def contexto(pw, base, usuario="gerente1", clave="ClaveGerente12345"):
    ctx = pw.chromium.launch().new_context(viewport={"width": 1280, "height": 800})
    r = ctx.request.post(base + "/api/login", data={"username": usuario, "password": clave})
    assert r.ok, r.text()
    csrf = r.json()["csrf"]
    pg = ctx.new_page()
    return ctx, pg, csrf


def test_cifras_coinciden_con_api(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, pg, _ = contexto(pw, serv)
        pg.goto(serv + "/resumen")
        espera_valor(pg, "ingresos_subtotal")
        api = ctx.request.get(serv + "/api/kpis", params={"ids": "ingresos_subtotal,gastos_totales,utilidad_operativa,margen_operativo_pct,disponibilidad_pct,satisfaccion_promedio", "desde": "2027-01-01", "hasta": "2027-12-31"}).json()
        for kid, k in api["kpis"].items():
            dom = pg.get_attribute(f"#kpi-{kid}", "data-valor")
            if k["value"] is None:
                assert dom in (None, ""), (kid, dom)
            else:
                assert dom is not None and abs(float(dom) - k["value"]) < 0.011, (kid, dom, k["value"])
        assert "Datos al" in pg.content() or "Data as of" in pg.content()
        ctx.close()
    finally:
        pw.stop()


def test_cambia_sucursal_actualiza(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, pg, _ = contexto(pw, serv, "admin", "ClaveAdmin123456")
        pg.goto(serv + "/resumen")
        espera_valor(pg, "ingresos_subtotal")
        antes = pg.get_attribute("#kpi-ingresos_subtotal", "data-valor")
        api = ctx.request.get(serv + "/api/kpis", params={"ids": "ingresos_subtotal", "desde": "2027-01-01", "hasta": "2027-12-31", "sucursales": "1"}).json()
        despues_esperado = str(api["kpis"]["ingresos_subtotal"]["value"])
        pg.select_option("#f-suc", "1")
        espera_valor(pg, "ingresos_subtotal", despues_esperado)
        despues = pg.get_attribute("#kpi-ingresos_subtotal", "data-valor")
        assert despues is not None and abs(float(despues) - float(despues_esperado)) < 0.011
        assert antes != despues
        ctx.close()
    finally:
        pw.stop()


def test_subir_cambia_sin_recargar(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, pg, csrf = contexto(pw, serv, "admin", "ClaveAdmin123456")
        pg.goto(serv + "/resumen")
        espera_valor(pg, "ingresos_subtotal")
        cargas = []
        pg.on("load", lambda: cargas.append(1))
        import io
        import openpyxl
        libro = openpyxl.Workbook()
        hoja = libro.active
        cols = ["id_factura", "id_sucursal", "id_servicio", "numero_factura", "fecha_emision", "fecha_vencimiento", "cliente_nombre", "cliente_ruc", "cantidad", "precio_unitario", "subtotal", "iva_porcentaje", "iva", "total", "estado", "fecha_pago", "dias_cobro", "metodo_pago", "vendedor_id", "creado_en"]
        hoja.append(cols)
        hoja.append([60001, 1, 1, "9-9-9", "2027-06-15", "2027-07-15", "Nuevo", 9999900999001, 2, 100.0, 200.0, 15, 30.0, 230.0, "Pendiente", "", "", "Efectivo", 8, "2027-06-15"])
        buf = io.BytesIO()
        libro.save(buf)
        mp = {"archivo": {"name": "extra.xlsx", "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "buffer": buf.getvalue()}}
        r = ctx.request.post(serv + "/api/upload/preview", multipart=mp, headers={"X-CSRF-Token": csrf})
        assert r.ok, r.text()
        pid = r.json()["id"]
        assert r.json()["can_commit"]
        r2 = ctx.request.post(serv + "/api/upload/commit", data={"preview_id": pid, "mode": "upsert"}, headers={"X-CSRF-Token": csrf})
        assert r2.ok, r2.text()
        api = ctx.request.get(serv + "/api/kpis", params={"ids": "ingresos_subtotal", "desde": "2027-01-01", "hasta": "2027-12-31"}).json()
        espera_valor(pg, "ingresos_subtotal", str(api["kpis"]["ingresos_subtotal"]["value"]))
        assert not cargas, "la pagina se recargo"
        dom = pg.get_attribute("#kpi-ingresos_subtotal", "data-valor")
        assert dom is not None and abs(float(dom) - api["kpis"]["ingresos_subtotal"]["value"]) < 0.011
        ctx.close()
    finally:
        pw.stop()


def test_sin_datos_mensaje(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, pg, _ = contexto(pw, serv)
        pg.goto(serv + "/resumen")
        espera_valor(pg, "ingresos_subtotal")
        pg.fill("#f-desde", "2030-01")
        pg.fill("#f-hasta", "2030-01")
        pg.dispatch_event("#f-hasta", "change")
        pg.wait_for_selector("#sin-datos:not([hidden])", timeout=30000)
        assert "Sin datos" in pg.inner_text("#sin-datos") or "No data" in pg.inner_text("#sin-datos")
        ctx.close()
    finally:
        pw.stop()


def test_rendimiento_menos_2s(serv):
    import urllib.request
    import json as js
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, _, _ = contexto(pw, serv)
        h = {"Cookie": "; ".join(f'{c["name"]}={c["value"]}' for c in ctx.cookies(serv))}
        req = urllib.request.Request(serv + "/api/kpis?ids=ingresos_subtotal,gastos_totales,utilidad_operativa,margen_operativo_pct,disponibilidad_pct,satisfaccion_promedio&desde=2027-01-01&hasta=2027-12-31", headers=h)
        ini = time.perf_counter()
        d = js.load(urllib.request.urlopen(req, timeout=30))
        dt = time.perf_counter() - ini
        assert d["kpis"]["ingresos_subtotal"]["value"] is not None
        assert dt < 2.0, f"tardo {dt:.2f}s"
        ctx.close()
    finally:
        pw.stop()


def test_capturas_resumen(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        dest = ROOT / "docs" / "capturas"
        dest.mkdir(parents=True, exist_ok=True)
        for tema in ("claro", "oscuro"):
            for idioma in ("es", "en"):
                ctx, pg, _ = contexto(pw, serv)
                pg.add_init_script(f"localStorage.setItem('tema','{tema}');localStorage.setItem('idioma','{idioma}');")
                pg.goto(serv + "/resumen")
                espera_valor(pg, "ingresos_subtotal")
                pg.wait_for_timeout(2500)
                ruta = dest / f"resumen-{tema}-{idioma}.png"
                pg.screenshot(path=str(ruta))
                assert ruta.exists() and ruta.stat().st_size > 10_000
                ctx.close()
    finally:
        pw.stop()
