"""Pruebas de la Tarea 11: ventas/cobranza y gastos, presupuesto y capturas."""
import io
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
    db = tmp / "v.db"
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
                             "--port", "8136"], cwd=str(ROOT), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        import urllib.request
        for _ in range(40):
            try:
                urllib.request.urlopen("http://127.0.0.1:8136/health", timeout=2)
                break
            except Exception:
                time.sleep(1)
        yield "http://127.0.0.1:8136"
    finally:
        proc.terminate()


def contexto(pw, base, usuario="gerente1", clave="ClaveGerente12345"):
    ctx = pw.chromium.launch().new_context(viewport={"width": 1280, "height": 800})
    r = ctx.request.post(base + "/api/login", data={"username": usuario, "password": clave})
    assert r.ok, r.text()
    csrf = r.json()["csrf"]
    return ctx, csrf


def espera(pg, kid, esperado=None, timeout=30):
    ini = time.time()
    while time.time() - ini < timeout:
        v = pg.get_attribute(f"#kpi-{kid}", "data-valor")
        if v not in (None, ""):
            if esperado is None:
                return v
            try:
                if abs(float(v) - float(esperado)) < 0.011:
                    return v
            except (ValueError, TypeError):
                if v == esperado:
                    return v
        time.sleep(0.5)
    raise AssertionError(f"sin valor {kid}: {pg.get_attribute(f'#kpi-{kid}', 'data-valor')}")


def test_ventas_cifras_y_filtro(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, _ = contexto(pw, serv)
        pg = ctx.new_page()
        pg.goto(serv + "/ventas")
        espera(pg, "ticket_promedio")
        api = ctx.request.get(serv + "/api/kpis", params={"ids": "facturas_emitidas,ticket_promedio,dias_cobro_promedio", "desde": "2027-01-01", "hasta": "2027-12-31"}).json()
        for kid, k in api["kpis"].items():
            dom = pg.get_attribute(f"#kpi-{kid}", "data-valor")
            assert dom is not None and abs(float(dom) - k["value"]) < 0.011, (kid, dom, k["value"])
        api1 = ctx.request.get(serv + "/api/kpis", params={"ids": "ticket_promedio", "desde": "2027-01-01", "hasta": "2027-12-31", "sucursales": "1"}).json()
        pg.select_option("#f-suc", "1")
        espera(pg, "ticket_promedio", api1["kpis"]["ticket_promedio"]["value"])
        ctx.close()
    finally:
        pw.stop()


def test_gastos_cifras_y_presupuesto(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, csrf = contexto(pw, serv, "admin", "ClaveAdmin123456")
        pg = ctx.new_page()
        pg.goto(serv + "/gastos")
        espera(pg, "gastos_insumos")
        pg.wait_for_selector("#p-pres:has-text('Sube el presupuesto')", timeout=30000)
        assert "Sube el presupuesto" in pg.inner_text("#p-pres")
        api = ctx.request.get(serv + "/api/kpis", params={"ids": "gastos_insumos,gastos_servicios_basicos,gastos_mantenimiento", "desde": "2027-01-01", "hasta": "2027-12-31"}).json()
        for kid, k in api["kpis"].items():
            dom = pg.get_attribute(f"#kpi-{kid}", "data-valor")
            assert dom is not None and abs(float(dom) - k["value"]) < 0.011, (kid, dom, k["value"])
        # presupuesto de ejemplo marcado como prueba
        tpl = ctx.request.get(serv + "/api/upload/template/presupuesto_mensual")
        assert tpl.ok
        import openpyxl
        libro = openpyxl.load_workbook(io.BytesIO(tpl.body()))
        hoja = libro.active
        hoja.delete_rows(2, hoja.max_row)
        hoja.append([1, 1, "2027-03", "insumos", 500.0, "2027-03-01"])
        hoja.append([2, 1, "2027-03", "nomina", 30000.0, "2027-03-01"])
        buf = io.BytesIO()
        libro.save(buf)
        mp = {"archivo": {"name": "presupuesto.xlsx", "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "buffer": buf.getvalue()}}
        r = ctx.request.post(serv + "/api/upload/preview", multipart=mp, headers={"X-CSRF-Token": csrf})
        assert r.ok, r.text()
        assert r.json()["can_commit"], r.json()["errors"]
        r2 = ctx.request.post(serv + "/api/upload/commit", data={"preview_id": r.json()["id"], "mode": "append", "is_test": True}, headers={"X-CSRF-Token": csrf})
        assert r2.ok, r2.text()
        r3 = ctx.request.get(serv + "/api/presupuesto/comparacion", params={"desde": "2027-01", "hasta": "2027-12"})
        assert r3.ok
        assert r3.json()["tiene_presupuesto"] is True
        assert any(f["rubro"] == "insumos" and f["mes"] == "2027-03" for f in r3.json()["filas"])
        f = next(x for x in r3.json()["filas"] if x["rubro"] == "insumos")
        assert f["estado"] in ("verde", "amarillo", "rojo")
        pg.reload()
        espera(pg, "gastos_insumos")
        pg.wait_for_selector("text=insumos", timeout=30000)
        assert "insumos" in pg.content()
        ctx.close()
    finally:
        pw.stop()


def test_capturas_ventas_gastos(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        dest = ROOT / "docs" / "capturas"
        dest.mkdir(parents=True, exist_ok=True)
        for pagina in ("ventas", "gastos"):
            for tema in ("claro", "oscuro"):
                for idioma in ("es", "en"):
                    ctx, _ = contexto(pw, serv)
                    pg = ctx.new_page()
                    pg.add_init_script(f"localStorage.setItem('tema','{tema}');localStorage.setItem('idioma','{idioma}');")
                    pg.goto(serv + f"/{pagina}")
                    espera(pg, "gastos_insumos" if pagina == "gastos" else "ticket_promedio")
                    pg.wait_for_timeout(2500)
                    ruta = dest / f"{pagina}-{tema}-{idioma}.png"
                    pg.screenshot(path=str(ruta))
                    assert ruta.exists() and ruta.stat().st_size > 10_000
                    ctx.close()
    finally:
        pw.stop()
