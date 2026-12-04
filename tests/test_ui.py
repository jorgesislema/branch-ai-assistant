"""Pruebas de la Tarea 09: i18n completo, sin CDN y capturas claro/oscuro es/en."""
import json
import re
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "app" / "static"


def claves_html() -> set[str]:
    claves = set()
    for f in STATIC.rglob("*.html"):
        claves |= set(re.findall(r'data-i18n="([^"]+)"', f.read_text(encoding="utf-8")))
    return claves


def test_i18n_claves_en_ambos_idiomas():
    es = json.loads((STATIC / "i18n" / "es.json").read_text(encoding="utf-8"))
    en = json.loads((STATIC / "i18n" / "en.json").read_text(encoding="utf-8"))

    def tiene(d, clave):
        v = d
        for p in clave.split("."):
            v = v.get(p) if isinstance(v, dict) else None
        return isinstance(v, str) and bool(v.strip())

    faltan = [c for c in claves_html() if not (tiene(es, c) and tiene(en, c))]
    assert not faltan, f"claves sin traducir: {faltan[:10]}"


def test_sin_recursos_externos():
    mal = []
    for f in list(STATIC.rglob("*.html")) + list(STATIC.rglob("*.js")) + list(STATIC.rglob("*.css")):
        if "vendor" in f.parts:
            continue
        for i, linea in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            s = linea.strip()
            if s.startswith("//") or s.startswith("*") or s.startswith("/*"):
                continue
            if re.search(r'src="http|href="http|url\(http|from "http|from \'http', s):
                mal.append(f"{f.name}:{i}")
    assert not mal, mal


def test_echarts_local_con_licencia():
    js = STATIC / "vendor" / "echarts.min.js"
    assert js.exists() and js.stat().st_size > 500_000
    assert (STATIC / "vendor" / "ECHARTS_LICENSE").exists()
    assert (STATIC / "vendor" / "NOTICE").exists()
    demo = (STATIC / "demo-ui.html").read_text(encoding="utf-8")
    assert "/static/vendor/echarts.min.js" in demo
    lic = (ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
    assert "ECharts" in lic and "Apache-2.0" in lic


def test_js_sintaxis_valida():
    import shutil
    import subprocess as sp
    if not shutil.which("node"):
        pytest.skip("sin node")
    for f in sorted(STATIC.rglob("*.js")):
        if "vendor" in f.parts:
            continue
        r = sp.run(["node", "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, f"{f.name}: {r.stderr[:300]}"


def test_demo_capturas_4_combinaciones():
    pw = pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright
    proc = subprocess.Popen(["python", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                             "--port", "8123"], cwd=str(ROOT),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(30):
            try:
                import urllib.request
                urllib.request.urlopen("http://127.0.0.1:8123/health", timeout=2)
                break
            except Exception:
                time.sleep(1)
        dest = ROOT / "docs" / "capturas"
        dest.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as p:
            nav = p.chromium.launch().new_context(viewport={"width": 1280, "height": 800}).new_page()
            for tema in ("claro", "oscuro"):
                for idioma in ("es", "en"):
                    nav.goto("http://127.0.0.1:8123/demo-ui")
                    nav.evaluate(f"() => {{ localStorage.setItem('tema','{tema}'); localStorage.setItem('idioma','{idioma}'); }}")
                    nav.reload()
                    nav.wait_for_timeout(2500)
                    ruta = dest / f"demo-{tema}-{idioma}.png"
                    nav.screenshot(path=str(ruta))
                    assert ruta.exists() and ruta.stat().st_size > 10_000, ruta
            nav.close()
    finally:
        proc.terminate()
