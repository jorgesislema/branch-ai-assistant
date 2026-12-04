"""Pruebas de la Tarea 14: panel del auditor, seguimiento y muestreo."""
import subprocess
import time
from pathlib import Path

import pytest

from app.auditor import evaluar, habiles_entre, muestra

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def serv():
    import tempfile
    from app.db import connect, init_schema
    from app.security import hash_clave
    from tools.seed import aplicar_synthetic, cargar_base
    tmp = Path(tempfile.mkdtemp())
    db = tmp / "a.db"
    from app.config import settings
    settings.db_path = db
    settings.upload_dir = tmp / "uploads"
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("auditor", hash_clave("ClaveAuditor1234"), "auditor", 1))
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
                             "--port", "8132", "--log-level", "error"], cwd=str(ROOT), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        import urllib.request
        for _ in range(40):
            try:
                urllib.request.urlopen("http://127.0.0.1:8132/health", timeout=2)
                break
            except Exception:
                time.sleep(1)
        yield ("http://127.0.0.1:8132", tmp)
    finally:
        proc.terminate()


def contexto(pw, base, usuario="auditor", clave="ClaveAuditor1234"):
    ctx = pw.chromium.launch().new_context(viewport={"width": 1280, "height": 800})
    r = ctx.request.post(base + "/api/login", data={"username": usuario, "password": clave})
    assert r.ok, r.text()
    return ctx, r.json()["csrf"]


def test_inyectados_aparecen(tmp_path):
    from app.db import connect, init_schema
    db = tmp_path / "i.db"
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO empresas VALUES (1,'E',1,'Ecuador','USD','1','e@x.com',1,'2027-01-01','2027-01-01')")
    conn.execute("INSERT INTO sucursales VALUES (1,1,'S','D','C','P','Ecuador','1','1','e@x.com','H',0,0,1,'2027-01-01','2027-01-01')")
    conn.execute("INSERT INTO servicios VALUES (1,'S','D','Soporte','hora',1.0,'USD',60,1,'2027-01-01','2027-01-01')")
    conn.execute("INSERT INTO empleados VALUES (8,1,'N',1,'V','Ventas','2020-01-01',500.0,'Tiempo completo','e@x.com','1','Activo','2027-01-01')")
    conn.execute("INSERT INTO facturacion_clientes (id_factura,id_sucursal,id_servicio,numero_factura,fecha_emision,fecha_vencimiento,cliente_nombre,cliente_ruc,cantidad,precio_unitario,subtotal,iva_porcentaje,iva,total,estado,metodo_pago,vendedor_id,creado_en) VALUES (1,1,1,'9-1','2027-01-05','2027-02-05','C',1,1,10.0,10.0,15,1.5,11.5,'Pendiente','Efectivo',8,'2027-01-05')")
    conn.execute("INSERT INTO facturacion_clientes (id_factura,id_sucursal,id_servicio,numero_factura,fecha_emision,fecha_vencimiento,cliente_nombre,cliente_ruc,cantidad,precio_unitario,subtotal,iva_porcentaje,iva,total,estado,metodo_pago,vendedor_id,creado_en) VALUES (2,1,1,'9-1','2027-01-06','2027-02-06','C',1,1,10.0,10.0,15,1.5,11.5,'Pendiente','Efectivo',8,'2027-01-06')")
    conn.execute("INSERT INTO compras_insumos (id_compra,id_sucursal,fecha_compra,proveedor,categoria,descripcion,cantidad,precio_unitario,monto_total,metodo_pago,factura_numero,estado,creado_en) VALUES (1,1,'2027-01-05','P','Oficina','D',1,10.0,10.0,'Efectivo','', 'Pendiente','2027-01-05')")
    conn.commit()
    hs = {h["clave"]: h for h in evaluar(conn)}
    assert "facturacion:numero_duplicado" in hs
    assert "compras:sin_factura" in hs
    conn.close()


def test_cartera_sintetica_2027_09(serv):
    base, _ = serv
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, _ = contexto(pw, base, "admin", "ClaveAdmin123456")
        r = ctx.request.get(base + "/api/auditoria/hallazgos", params={"ref": "2027-09-30"})
        hs = {h["clave"]: h for h in r.json()["hallazgos"]}
        cart = [h for h in hs.values() if h["clave"] == "cartera:vencida_alta"]
        assert cart, "la cartera vencida de 2027-09 debe aparecer como hallazgo"
        from app.db import connect as _cx
        from app.config import settings as _s
        # valor independiente por SQL: vencidas o pendientes vencidas al corte
        _c = _cx(_s.db_path)
        esp = _c.execute("SELECT COALESCE(SUM(total),0) FROM facturacion_clientes WHERE (estado='Vencida' OR (estado='Pendiente' AND fecha_vencimiento<'2027-09-30')) AND fecha_emision<='2027-09-30'").fetchone()[0]
        _c.close()
        assert abs(cart[0]["filas"][0]["monto"] - esp) < 0.011
        assert cart[0]["filas"][0]["monto"] > 2000
        ctx.close()
    finally:
        pw.stop()


def test_dias_habiles_y_plazo():
    from datetime import date
    assert habiles_entre(date(2022, 3, 10), date(2022, 3, 12)) == 1
    assert habiles_entre(date(2022, 3, 11), date(2022, 3, 14)) == 1


def test_hallazgos_reales():
    from app.db import connect
    conn = connect("data/branch.db")
    hs = {h["clave"]: h for h in evaluar(conn)}
    prov = hs.get("mantenimiento:proveedor_no_autorizado")
    assert prov and prov["n"] == 50 and abs(sum(f["costo"] for f in prov["filas"]) - 9380.0) < 0.011
    assert any("sin lista" in prov["resumen"] for _ in [0])
    dob = hs.get("clientes:doble_ruc")
    assert dob and dob["n"] == 2
    nombres = {f["cliente"] for f in dob["filas"]}
    assert "Clínica Veterinaria Huellitas" in nombres and "Estudio Contable Torres & Cía" in nombres
    cero = hs.get("reclamos:satisfaccion_cero")
    assert cero and cero["n"] == 8
    q = Path("data/quarantine/asistencia_personal.csv").read_text(encoding="utf-8")
    assert "\n54," in q or ",54," in q
    par = [h for h in hs.values() if h["clave"].startswith("calidad:parecido")]
    assert any("Limpiedad" in str(h["filas"]) and "Limpieza" in str(h["filas"]) for h in par), [h["clave"] for h in par]
    sal = hs.get("personal:salario_bajo_sbu")
    assert sal and sal["n"] >= 2
    assert sum(1 for f in sal["filas"] if f["cargo"] == "Conserje") >= 2
    import sqlite3 as _s
    c2 = _s.connect("data/branch.db")
    n = c2.execute("SELECT COUNT(*) FROM empleados WHERE estado='Activo' AND tipo_contrato='Tiempo completo' AND salario_base<482").fetchone()[0]
    assert sal["n"] == n
    conn.close()


def test_seguimiento_y_bitacora(serv):
    base, _ = serv
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, csrf = contexto(pw, base)
        h = "personal:salario_bajo_sbu"
        r = ctx.request.get(base + "/api/auditoria/hallazgos")
        hid = next(x["id"] for x in r.json()["hallazgos"] if x["clave"] == h)
        for est in ("Plan de acción", "En curso", "Cerrado"):
            r = ctx.request.post(base + f"/api/hallazgos/{hid}/estado", data={"estado": est, "nota": "t"}, headers={"X-CSRF-Token": csrf})
            assert r.ok, r.text()
        r = ctx.request.post(base + f"/api/hallazgos/{hid}/revision", data={"nota": "visto"}, headers={"X-CSRF-Token": csrf})
        assert r.ok
        r = ctx.request.post(base + f"/api/hallazgos/{hid}/estado", data={"estado": "Verificado", "nota": "ok"}, headers={"X-CSRF-Token": csrf})
        assert r.ok, r.text()
        r = ctx.request.get(base + "/api/auditoria/hallazgos")
        assert next(x for x in r.json()["hallazgos"] if x["clave"] == h)["estado"] == "En curso"
        r = ctx.request.get(base + "/api/audit/verify")
        assert r.json()["integra"] is True
        ctx.close()
    finally:
        pw.stop()


def test_muestra_repetible(serv):
    base, _ = serv
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, _ = contexto(pw, base)
        a = ctx.request.get(base + "/api/auditoria/muestra", params={"tabla": "compras_insumos", "n": 5, "semilla": 7}).json()
        b = ctx.request.get(base + "/api/auditoria/muestra", params={"tabla": "compras_insumos", "n": 5, "semilla": 7}).json()
        assert [f["id_compra"] for f in a["filas"]] == [f["id_compra"] for f in b["filas"]]
        ctx.close()
    finally:
        pw.stop()


def test_mes_cerrado_bloquea(serv):
    base, _ = serv
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, csrf = contexto(pw, base, "admin", "ClaveAdmin123456")
        r = ctx.request.post(base + "/api/periodos/cerrar", data={"mes": "2027-03", "motivo": "cierre"}, headers={"X-CSRF-Token": csrf})
        assert r.ok, r.text()
        ctx2, csrf2 = contexto(pw, base, "ana", "ClaveAna1234567")
        import io
        import openpyxl
        libro = openpyxl.Workbook()
        hoja = libro.active
        hoja.append(["id_compra", "id_sucursal", "fecha_compra", "proveedor", "categoria", "descripcion", "cantidad", "precio_unitario", "monto_total", "metodo_pago", "factura_numero", "estado", "creado_en"])
        hoja.append([70001, 1, "2027-03-10", "P", "Oficina", "D", 1, 10.0, 10.0, "Efectivo", "F-1", "Pagado", "2027-03-10"])
        buf = io.BytesIO()
        libro.save(buf)
        mp = {"archivo": {"name": "x.xlsx", "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "buffer": buf.getvalue()}}
        r = ctx2.request.post(base + "/api/upload/preview", multipart=mp, headers={"X-CSRF-Token": csrf2})
        pid = r.json()["id"]
        r2 = ctx2.request.post(base + "/api/upload/commit", data={"preview_id": pid, "mode": "append"}, headers={"X-CSRF-Token": csrf2})
        assert r2.status == 400 and "cerrado" in r2.text().lower()
        r = ctx.request.post(base + "/api/upload/preview", multipart=mp, headers={"X-CSRF-Token": csrf})
        r3 = ctx.request.post(base + "/api/upload/commit", data={"preview_id": r.json()["id"], "mode": "append", "motivo": "ajuste"}, headers={"X-CSRF-Token": csrf})
        assert r3.ok, r3.text()
        ctx.close()
        ctx2.close()
    finally:
        pw.stop()


def test_pantalla_y_exportar(serv):
    base, _ = serv
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx, _ = contexto(pw, base)
        pg = ctx.new_page()
        pg.goto(base + "/auditoria")
        pg.wait_for_selector("#tabla table", timeout=60000)
        pg.wait_for_timeout(2000)
        assert "alta" in pg.content()
        r = ctx.request.get(base + "/api/auditoria/exportar")
        assert r.ok and "proveedor_no_autorizado" in r.text()
        r = ctx.request.get(base + "/api/audit/verify")
        assert "ntegra" in r.text()
        ctx.close()
    finally:
        pw.stop()
