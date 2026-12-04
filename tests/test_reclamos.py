"""Pruebas de la Tarea 13: reclamos/satisfaccion y comparador."""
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
                             "--port", "8133"], cwd=str(ROOT), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        import urllib.request
        for _ in range(40):
            try:
                urllib.request.urlopen("http://127.0.0.1:8133/health", timeout=2)
                break
            except Exception:
                time.sleep(1)
        yield "http://127.0.0.1:8133"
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
    raise AssertionError(f"sin valor {kid}")


def test_reclamos_cifras(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, _ = contexto(pw, serv)
        pg = ctx.new_page()
        pg.goto(serv + "/reclamos")
        espera(pg, "satisfaccion_promedio")
        api = ctx.request.get(serv + "/api/kpis", params={"ids": "reclamos_recibidos,satisfaccion_promedio,tiempo_medio_resolucion", "desde": "2027-01-01", "hasta": "2027-12-31"}).json()
        for kid, k in api["kpis"].items():
            dom = pg.get_attribute(f"#kpi-{kid}", "data-valor")
            assert dom is not None and abs(float(dom) - k["value"]) < 0.011, (kid, dom, k["value"])
        r = ctx.request.get(serv + "/api/reclamos/abiertos")
        assert r.ok and isinstance(r.json()["abiertos"], list)
        ctx.close()
    finally:
        pw.stop()


def test_comparador_1_y_2(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, _ = contexto(pw, serv, "admin", "ClaveAdmin123456")
        pg = ctx.new_page()
        pg.goto(serv + "/comparador")
        pg.wait_for_selector("#p-radar .cuerpo", timeout=30000)
        pg.wait_for_timeout(3000)
        assert "S1" in pg.content() and "S2" in pg.content()
        api = ctx.request.get(serv + "/api/kpis", params={"ids": "ingresos_subtotal", "desde": "2027-01-01", "hasta": "2027-12-31", "sucursales": "1,2", "por": "sucursal"}).json()
        assert api["kpis"]["ingresos_subtotal"].get("desglose")
        ctx.close()
    finally:
        pw.stop()


def test_capturas_reclamos_comparador(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        dest = ROOT / "docs" / "capturas"
        dest.mkdir(parents=True, exist_ok=True)
        for pagina, kid in (("reclamos", "satisfaccion_promedio"), ("comparador", None)):
            for tema in ("claro", "oscuro"):
                for idioma in ("es", "en"):
                    ctx, _ = contexto(pw, serv, "admin", "ClaveAdmin123456") if pagina == "comparador" else contexto(pw, serv)
                    pg = ctx.new_page()
                    pg.add_init_script(f"localStorage.setItem('tema','{tema}');localStorage.setItem('idioma','{idioma}');")
                    pg.goto(serv + f"/{pagina}")
                    if kid:
                        espera(pg, kid)
                    else:
                        pg.wait_for_selector("#p-radar .cuerpo", timeout=30000)
                    pg.wait_for_timeout(2500)
                    ruta = dest / f"{pagina}-{tema}-{idioma}.png"
                    pg.screenshot(path=str(ruta))
                    assert ruta.exists() and ruta.stat().st_size > 10_000
                    ctx.close()
    finally:
        pw.stop()
