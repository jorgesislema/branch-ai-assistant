import subprocess, time, tempfile, os
from pathlib import Path
ROOT = Path(".").resolve()
tmp = Path(tempfile.mkdtemp())
db = tmp / "v.db"
from app.db import connect, init_schema
from app.security import hash_clave
from tools.seed import aplicar_synthetic, cargar_base
conn = connect(db); init_schema(conn)
conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)", ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
conn.execute("INSERT INTO users (username, pw_hash, role, sucursal_id, mobile_allowed) VALUES (?,?,?,?,?)", ("gerente1", hash_clave("ClaveGerente12345"), "gerente", 1, 1))
conn.commit(); conn.close()
conn = connect(db); cargar_base(conn, quar_dir=tmp/"q"); aplicar_synthetic(conn); conn.close()
env = dict(os.environ, DB_PATH=str(db), UPLOAD_DIR=str(tmp/"u"))
proc = subprocess.Popen(["python","-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8150"], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    import urllib.request
    for _ in range(40):
        try:
            urllib.request.urlopen("http://127.0.0.1:8150/health", timeout=2); break
        except Exception: time.sleep(1)
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    ctx = pw.chromium.launch().new_context(viewport={"width":1280,"height":800})
    pg = ctx.new_page()
    pg.goto("http://127.0.0.1:8150/")
    pg.evaluate("(async () => { await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'gerente1',password:'ClaveGerente12345'})}); })()")
    pg.wait_for_timeout(400)
    pg.goto("http://127.0.0.1:8150/resumen")
    pg.wait_for_selector("#lateral nav a", timeout=15000)
    for _ in range(30):
        v = pg.get_attribute("#kpi-ingresos_subtotal", "data-valor")
        if v not in (None, ""): break
        time.sleep(1)
    print("ingresos:", pg.get_attribute("#kpi-ingresos_subtotal", "data-valor"))
    print("desde opts:", pg.evaluate("document.getElementById('f-desde').options.length"), "tiene 2028-01:", pg.evaluate("[...document.getElementById('f-desde').options].some(o=>o.value==='2028-01')"))
    print("sin-datos hidden antes:", pg.evaluate("document.getElementById('sin-datos').hidden"))
    pg.select_option("#f-desde", "2028-01")
    pg.select_option("#f-hasta", "2028-01")
    time.sleep(4)
    print("desde:", pg.evaluate("document.getElementById('f-desde').value"), "hasta:", pg.evaluate("document.getElementById('f-hasta').value"))
    print("sin-datos hidden despues:", pg.evaluate("document.getElementById('sin-datos').hidden"))
    vals = pg.evaluate("[...document.querySelectorAll('[id^=kpi-]')].map(e=>e.id+':'+e.getAttribute('data-valor')).join(' | ')")
    print("kpis:", vals.encode("ascii","replace").decode())
    ctx.close(); pw.stop()
finally:
    proc.terminate()
