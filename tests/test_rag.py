"""Pruebas de la Tarea 16: RAG sobre manuales con FTS5 y permisos por rol."""
import pytest

from app.db import connect, init_schema
from app.rag import buscar_preguntas, ingest_docs, permiso, search


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("rag")
    db = tmp / "r.db"
    conn = connect(db)
    init_schema(conn)
    n = ingest_docs(conn)
    assert n > 10
    yield conn
    conn.close()


PREGUNTAS = [
    ("¿cómo se factura un servicio?", "Facturación"),
    ("¿cuál es la tarifa del IVA en Ecuador?", "Facturación"),
    ("¿qué hago ante una fuga de tubería?", "Mantenimiento"),
    ("proveedores autorizados de plomería", "Mantenimiento"),
    ("plazo de resolución de un reclamo de gravedad alta", "Atención al Cliente"),
    ("compensación máxima por pérdida de datos", "Atención al Cliente"),
    ("límite de horas extra por día", "Recursos Humanos"),
    ("tolerancia de tardanza en minutos", "Recursos Humanos"),
    ("horario de atención por WhatsApp", "Atención al Cliente"),
    ("¿cómo se registra un evento de mantenimiento?", "Mantenimiento"),
]


def test_10_preguntas_manual_correcto(base):
    for q, esp in PREGUNTAS:
        r = search(base, q, k=4)
        assert r, q
        assert any(esp in x["source"] for x in r[:2]), (q, [x["source"] for x in r[:2]])


def test_sin_relacion_vacio(base):
    assert search(base, "receta de ceviche con maní") == []
    assert search(base, "cuál es la capital de Francia") == []


def test_analista_sin_rrhh(base):
    r_ana = search(base, "límite de horas extra por día", rol="analista")
    assert r_ana and all("Recursos Humanos" not in x["source"] for x in r_ana)
    r_adm = search(base, "límite de horas extra por día", rol="admin")
    assert any("Recursos Humanos" in x["source"] for x in r_adm)
    assert permiso("Manual de Recursos Humanos.md") == ("admin", "gerente")
    assert "analista" in permiso("Manual de Mantenimiento.md")


def test_preguntas_como_ejemplos(base):
    r = buscar_preguntas(base, "¿cómo se factura un servicio?")
    assert r and all(x["source"] == "catalogo_preguntas_chatbot.md" for x in r)
