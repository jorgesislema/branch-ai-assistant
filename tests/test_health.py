"""Pruebas de la Tarea 01: arranque, salud y configuracion."""
import socket
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import settings
from app.main import VERSION, app
from run import puerto_libre

ROOT = Path(__file__).resolve().parent.parent


def test_health_responde_ok():
    cliente = TestClient(app)
    r = cliente.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "version": VERSION}
    assert VERSION == "0.1.0"


def test_env_example_cubre_config():
    lineas = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    claves = {l.split("=")[0].strip() for l in lineas if l and not l.startswith("#") and "=" in l}
    campos = set(type(settings).model_fields.keys())
    esperadas = {c.upper() for c in campos}
    faltan = esperadas - claves
    assert not faltan, f"faltan en .env.example: {sorted(faltan)}"


def test_about_muestra_notice():
    cliente = TestClient(app)
    r = cliente.get("/about")
    assert r.status_code == 200
    aviso = (ROOT / "NOTICE").read_text(encoding="utf-8").splitlines()[1].strip()
    assert aviso in r.text
    r2 = cliente.get("/")
    assert r2.status_code == 200
    assert "/about" in r2.text


def test_puerto_ocupado_elige_otro():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        ocupado = int(s.getsockname()[1])
        elegido = puerto_libre("127.0.0.1", ocupado)
        assert elegido != ocupado
        assert puerto_libre("127.0.0.1", 0) > 0
