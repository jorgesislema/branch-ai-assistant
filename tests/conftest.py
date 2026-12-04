"""Aislamiento entre pruebas: limpia el limitador de intentos por IP.

El limitador (`app.auth_routes._intentos_ip`) vive en la memoria del proceso
y todos los TestClient comparten la IP "testclient". Sin esta limpieza,
correr la suite completa supera 30 logins en 60 segundos y los ultimos
archivos reciben 429 aunque cada uno use su propia base temporal.
"""
import pytest


@pytest.fixture(autouse=True)
def _limpia_intentos_ip():
    from app import auth_routes as _a
    _a._intentos_ip.clear()
    yield
    _a._intentos_ip.clear()
