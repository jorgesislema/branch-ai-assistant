"""Pruebas de la Tarea 24A: formato.js con Intl, 20 casos en es y en."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "app" / "static" / "js" / "formato.js").read_text(encoding="utf-8")

CASOS = [
    ("Formato.moneda(-139818.94)", "-$139.818,94", "-$139,818.94"),
    ("Formato.moneda(-841386.89)", "-$841.386,89", "-$841,386.89"),
    ("Formato.moneda(0)", "$0,00", "$0.00"),
    ("Formato.moneda(null)", "—", "—"),
    ("Formato.compacto(1200000)", "$1,2 M", "$1.2M"),
    ("Formato.compacto(148400)", "$148 mil", "$148K"),
    ("Formato.compacto(-1200000)", "-$1,2 M", "-$1.2M"),
    ("Formato.compacto(99.5)", "$99,50", "$99.50"),
    ("Formato.porcentaje(27.55)", "27,6 %", "27.6%"),
    ("Formato.porcentaje(-3)", "-3,0 %", "-3.0%"),
    ("Formato.porcentaje(null)", "—", "—"),
    ("Formato.fecha('2026-12-03')", "03 dic 2026", "Dec 03, 2026"),
    ("Formato.fecha('')", "—", "—"),
    ("Formato.mesCorto('2027-01')", "ene 27", "Jan 27"),
    ("Formato.mesCorto('2027-12')", "dic 27", "Dec 27"),
    ("Formato.cambio(8.2,'sube').texto", "+8,2 %", "+8.2%"),
    ("Formato.cambio(8.2,'baja').bueno", False, False),
    ("Formato.cambio(-5,'baja').bueno", True, True),
    ("Formato.cambio(-5,'sube').bueno", False, False),
    ("Formato.cambio(0,'sube').flecha", "●", "●"),
    ("Formato.cambio(null,'sube').texto", "—", "—"),
    ("Formato.moneda(NaN)", "—", "—"),
]


@pytest.fixture(scope="module")
def pagina():
    pw = pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        nav = p.chromium.launch().new_context(viewport={"width": 800, "height": 600}).new_page()
        nav.goto("about:blank")
        nav.add_script_tag(content=JS)
        yield nav
        nav.close()


def test_veinte_casos_es_y_en(pagina):
    mal = []
    for expr, es, en in CASOS:
        r_es = pagina.evaluate(f"() => {{ document.documentElement.lang='es'; return {expr}; }}")
        r_en = pagina.evaluate(f"() => {{ document.documentElement.lang='en'; return {expr}; }}")
        if r_es != es or r_en != en:
            mal.append((expr, r_es, es, r_en, en))
    assert not mal, mal


def test_cambio_sube_baja(pagina):
    pagina.evaluate("() => { document.documentElement.lang='es'; }")
    sube = pagina.evaluate("() => Formato.cambio(8.2,'sube')")
    assert sube == {"flecha": "▲", "bueno": True, "texto": "+8,2 %"}
    baja = pagina.evaluate("() => Formato.cambio(8.2,'baja')")
    assert baja == {"flecha": "▲", "bueno": False, "texto": "+8,2 %"}
    cae = pagina.evaluate("() => { document.documentElement.lang='en'; return Formato.cambio(-5,'baja'); }")
    assert cae == {"flecha": "▼", "bueno": True, "texto": "-5.0%"}
