"""Prueba visual de la Tarea 24A: estructura única en todas las pantallas.

Claro/oscuro, es/en, 1280 y 1920 px: barra de 56 px, sin desborde, mismo menú,
sin palabras del otro idioma, sin input de mes, sin recursos externos.
Capturas de Resumen en las 8 combinaciones (docs/capturas/).
"""
import re
import subprocess
import time
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

PAGINAS = ["", "resumen", "ventas", "gastos", "mantenimiento", "personal",
           "reclamos", "comparador", "cargar", "calidad", "gobierno",
           "auditoria", "alertas", "informes", "gobierno-ia", "demo-ui"]

# Vocabulario de cromo para pureza de idioma. Sin cognados validos en ambos
# (plan, radar, ranking salen en el UI ingles: "Action plan", "radar", "Ranking").
ES = "abierto accesos accion acerca administracion alertas alta ano anos anterior antes antiguedad aprobar asistencia atencion atipicos auditoria baja bien bitacora borrar buscar cada calidad canal cancelar cargar cargas categoria cerrado cerrar clave cliente cobranza columna como comparador comparar con copiar costo curso datos del desde desvio disponibilidad dispositivos donde dueno embudo emitidas entre enviar equipos esta estado este factura fecha fila filas filtra filtrar filtros gastos gobierno guardar hace hasta horas inactiva inactivo informe informes ingresos inicio integra lado las licencias linaje los mal mantenimiento margen media mediana medida mensaje mes mora muestra nomina nulos nunca pagadas pantalla para pendiente periodo personal personalizado piramide por presupuesto programado promedio pronostico proveedor proximo quitar reclamos referencia regla reglas reparaciones resumen rota rubro satisfaccion semilla sesion sin sobre sucursal tasa tema tipo todas todos trimestre ultima ultimo umbral una unicos uso usuarios utilidad valor vence vencidas ventas ver verificado vivo".split()

EN = "about absenteeism alerts all approve arrivals audit availability average bad before broken calls cancel category channel claims client close collections compare copy cost custom customer data date days delete devices equipment expenses expired filters findings fixes funnel good governance hidden high hours inactive intact invoice issued last leave live loads logout low maintenance margin medium model never nothing open over overdue owner paid password payroll pending period permission previous profit provider pyramid quality quarter rate reference remove report reports revenue reviewed rule sales sample satisfaction save scheduled screen search seed send seniority show side staff state status summary test threshold until updated upload users value view warning year years".split()

ES_MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
EN_MESES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def _palabras(texto):
    return re.findall(r"[a-zA-Záéíóúñü]+", texto)


@pytest.fixture(scope="module")
def serv(tmp_path_factory):
    import tempfile
    from app.db import connect, init_schema
    from app.security import hash_clave
    from tools.seed import aplicar_synthetic, cargar_base
    tmp = Path(tempfile.mkdtemp())
    db = tmp / "v.db"
    from app.config import settings
    settings.db_path = db
    settings.upload_dir = tmp / "uploads"
    settings.report_dir = tmp / "reports"
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.commit()
    conn.close()
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp / "q")
    aplicar_synthetic(conn)
    conn.close()
    import os
    env = dict(os.environ, DB_PATH=str(db), UPLOAD_DIR=str(tmp / "uploads"), REPORT_DIR=str(tmp / "reports"))
    proc = subprocess.Popen(["python", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                             "--port", "8125"], cwd=str(ROOT), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        import urllib.request
        for _ in range(40):
            try:
                urllib.request.urlopen("http://127.0.0.1:8125/health", timeout=2)
                break
            except Exception:
                time.sleep(1)
        yield "http://127.0.0.1:8125"
    finally:
        proc.terminate()


def _contexto(pw, serv, tema, idioma):
    ctx = pw.chromium.launch().new_context(viewport={"width": 1280, "height": 800})
    pg = ctx.new_page()
    pg.add_init_script(f"localStorage.setItem('tema','{tema}');localStorage.setItem('idioma','{idioma}');")
    pg.goto(serv + "/")
    pg.evaluate("fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'admin',password:'ClaveAdmin123456'})})")
    pg.wait_for_timeout(500)
    return ctx


def test_visual_todas_las_pantallas(serv):
    pw = pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        menus = {}
        for tema in ("claro", "oscuro"):
            for idioma in ("es", "en"):
                ctx = _contexto(pw, serv, tema, idioma)
                for ancho in (1280, 1920):
                    for pagina in PAGINAS:
                        pg = ctx.new_page()
                        pg.set_viewport_size({"width": ancho, "height": 800})
                        mal = []
                        pg.on("request", lambda r: mal.append(r.url) if r.url.startswith("http") and "127.0.0.1:8125" not in r.url else None)
                        pg.goto(serv + "/" + pagina)
                        pg.wait_for_selector("#lateral nav a", timeout=15000)
                        pg.wait_for_timeout(2200)
                        h = pg.evaluate("document.querySelector('header.barra').getBoundingClientRect().height")
                        assert abs(h - 56) < 1.1, (pagina, tema, idioma, ancho, h)
                        desb = pg.evaluate("""[...document.querySelectorAll('body *')].filter((e) => { const cs = getComputedStyle(e); if (cs.textOverflow === 'ellipsis' || cs.overflowX === 'auto' || cs.overflowX === 'scroll' || e.closest('head') || e.closest('svg')) return false; return e.scrollWidth > e.clientWidth + 1; }).map((e) => e.tagName + '.' + (typeof e.className === 'string' ? e.className : '') + ':' + (e.textContent || '').slice(0, 40))""")
                        assert not desb, (pagina, tema, idioma, ancho, desb[:3])
                        items = pg.eval_on_selector_all("#lateral nav a .etiqueta", "els => els.map((e) => e.textContent)")
                        menus.setdefault((tema, idioma), {})[pagina] = items
                        assert pg.eval_on_selector_all("input[type=month]", "els => els.length") == 0, pagina
                        # Solo cromo del UI: los datos propios (nombres de clientes,
                        # tablas del catalogo, hallazgos, reglas) quedan en espanol.
                        cromo = pg.evaluate(
                            "[...document.querySelectorAll('#lateral, header.barra, .filtros, "
                            "select, #franja-prueba, .panel h3, button, th, [id^=kpi-] h3, "
                            ".semaforo, .kpi-cambio, .datos-al, .vacio')]"
                            ".map((e) => e.textContent || '').join(' ')")
                        plano, words = _norm(cromo), set(_palabras(_norm(cromo)))
                        if idioma == "en":
                            hay = [w for w in ES if w in words]
                            assert not hay, (pagina, tema, hay[:5])
                            for m in ES_MESES:
                                assert re.search(r"\b" + m + r"\b", cromo) is None, (pagina, m)
                        else:
                            hay = [w for w in EN if w in words]
                            assert not hay, (pagina, tema, hay[:5])
                            for m in EN_MESES:
                                assert re.search(r"\b" + m + r"\b", cromo) is None, (pagina, m)
                        assert not mal, (pagina, mal[:3])
                        if pagina == "resumen":
                            ruta = ROOT / "docs" / "capturas" / f"resumen-{tema}-{idioma}-{ancho}.png"
                            ruta.parent.mkdir(parents=True, exist_ok=True)
                            pg.screenshot(path=str(ruta))
                            assert ruta.exists() and ruta.stat().st_size > 10_000
                        pg.close()
                ctx.close()
        for (tema, idioma), por_pagina in menus.items():
            base = por_pagina["resumen"]
            assert len(base) >= 15, (tema, idioma, base)
            for pagina, items in por_pagina.items():
                assert items == base, (tema, idioma, pagina, items, base)
    finally:
        pw.stop()
