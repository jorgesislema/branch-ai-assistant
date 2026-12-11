"""Pruebas de la Tarea 22A: las políticas citan archivos y pruebas que existen.

Regla: toda ruta citada (app/, tests/, tools/, docs/) debe existir, salvo que
la misma línea la marque como Planeado (aún no construido, con su tarea).
Toda fila de control marcada Hecho debe citar su prueba.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DOCS = ["docs/DATA_GOVERNANCE.md", "docs/AI_GOVERNANCE.md", "docs/PRIVACY_LOPDP.md",
        "docs/MOBILE_DEVICE_POLICY.md", "docs/INCIDENT_RESPONSE.md"]

RUTA_RE = re.compile(r"`((?:app|tests|tools|docs)/[A-Za-z0-9_.\-/]+)`")


def _cita_viva(ruta: str) -> str:
    return ruta.rstrip(").,;:")


def test_rutas_citadas_existen():
    faltan = []
    for doc in DOCS:
        texto = (ROOT / doc).read_text(encoding="utf-8")
        for n, linea in enumerate(texto.splitlines(), 1):
            if "planead" in linea.lower():
                continue
            for m in RUTA_RE.finditer(linea):
                ruta = _cita_viva(m.group(1))
                if not (ROOT / ruta).exists():
                    faltan.append(f"{doc}:{n}:{ruta}")
    assert not faltan, faltan


def test_hecho_cita_prueba():
    mal = []
    for doc in DOCS:
        texto = (ROOT / doc).read_text(encoding="utf-8")
        en_cambios = False
        for n, linea in enumerate(texto.splitlines(), 1):
            if linea.startswith("## Cambios de esta versión"):
                en_cambios = True
            if en_cambios or linea.lstrip().startswith(">"):
                continue
            if "**Hecho**" in linea and "tests/" not in linea:
                mal.append(f"{doc}:{n}:{linea.strip()[:90]}")
    assert not mal, mal


def test_estados_contados():
    hechos = parciales = planeados = 0
    for doc in DOCS:
        texto = (ROOT / doc).read_text(encoding="utf-8")
        hechos += len(re.findall(r"\*\*Hecho\*\*", texto))
        parciales += len(re.findall(r"\*\*Parcial\*\*", texto))
        planeados += len(re.findall(r"\*\*[Pp]laneado", texto))
    assert hechos > 0, "ningún control Hecho"
    assert parciales + planeados > 0, "todo marcado Hecho sin brechas"
    assert hechos + parciales + planeados >= 20, (hechos, parciales, planeados)
