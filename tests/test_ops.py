"""Pruebas de la Tarea 12: mantenimiento/equipos y personal."""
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
    db = tmp / "o.db"
    from app.config import settings
    settings.db_path = db
    settings.upload_dir = tmp / "uploads"
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, sucursal_id, mobile_allowed) VALUES (?,?,?,?,?)",
                 ("gerente1", hash_clave("ClaveGerente12345"), "gerente", 1, 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("ana", hash_clave("ClaveAna1234567"), "analista", 1))
    conn.commit()
    conn.close()
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp / "q")
    aplicar_synthetic(conn)
    conn.close()
    import os
    env = dict(os.environ, DB_PATH=str(db), UPLOAD_DIR=str(tmp / "uploads"))
    proc = subprocess.Popen(["python", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                             "--port", "8134"], cwd=str(ROOT), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        import urllib.request
        for _ in range(40):
            try:
                urllib.request.urlopen("http://127.0.0.1:8134/health", timeout=2)
                break
            except Exception:
                time.sleep(1)
        yield "http://127.0.0.1:8134"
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


def test_mant_cifras(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, _ = contexto(pw, serv)
        pg = ctx.new_page()
        pg.goto(serv + "/mantenimiento")
        espera(pg, "horas_parado")
        api = ctx.request.get(serv + "/api/kpis", params={"ids": "eventos_mantenimiento,horas_parado,mttr_horas,valor_libros", "desde": "2027-01-01", "hasta": "2027-12-31"}).json()
        for kid, k in api["kpis"].items():
            if kid in ("valor_libros",):
                continue
            dom = pg.get_attribute(f"#kpi-{kid}", "data-valor")
            assert dom is not None and abs(float(dom) - k["value"]) < 0.011, (kid, dom, k["value"])
        ctx.close()
    finally:
        pw.stop()


def test_personal_cifras_y_sin_salarios(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, _ = contexto(pw, serv)
        pg = ctx.new_page()
        pg.goto(serv + "/personal")
        espera(pg, "ausentismo_pct")
        api = ctx.request.get(serv + "/api/kpis", params={"ids": "empleados_activos,ausentismo_pct,puntualidad_pct", "desde": "2027-01-01", "hasta": "2027-12-31"}).json()
        for kid, k in api["kpis"].items():
            dom = pg.get_attribute(f"#kpi-{kid}", "data-valor")
            assert dom is not None and abs(float(dom) - k["value"]) < 0.011, (kid, dom, k["value"])
        # gerente con licencias: nombres enmascarados, sin salarios completos
        r = ctx.request.get(serv + "/api/personal/licencias", params={"desde": "2027-01-01", "hasta": "2027-12-31"})
        assert r.ok
        filas = r.json()["licencias"]
        assert filas, "debe haber licencias en 2027"
        assert any("*****" in (x["nombre_completo"] or "") for x in filas)
        assert not any(isinstance(x["salario_base"], (int, float)) for x in filas)
        cuerpo = pg.content()
        assert "ClaveGerente" not in cuerpo
        ctx.close()
        # admin si ve completo
        ctx2, _ = contexto(pw, serv, "admin", "ClaveAdmin123456")
        r2 = ctx2.request.get(serv + "/api/personal/licencias", params={"desde": "2027-01-01", "hasta": "2027-12-31"})
        assert any(isinstance(x["salario_base"], (int, float)) for x in r2.json()["licencias"])
        ctx2.close()
    finally:
        pw.stop()


def test_capturas_mant_personal(serv):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        dest = ROOT / "docs" / "capturas"
        dest.mkdir(parents=True, exist_ok=True)
        for pagina, kid in (("mantenimiento", "horas_parado"), ("personal", "ausentismo_pct")):
            for tema in ("claro", "oscuro"):
                for idioma in ("es", "en"):
                    ctx, _ = contexto(pw, serv)
                    pg = ctx.new_page()
                    pg.add_init_script(f"localStorage.setItem('tema','{tema}');localStorage.setItem('idioma','{idioma}');")
                    pg.goto(serv + f"/{pagina}")
                    espera(pg, kid)
                    pg.wait_for_timeout(2500)
                    ruta = dest / f"{pagina}-{tema}-{idioma}.png"
                    pg.screenshot(path=str(ruta))
                    assert ruta.exists() and ruta.stat().st_size > 10_000
                    ctx.close()
    finally:
        pw.stop()
