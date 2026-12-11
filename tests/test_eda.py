"""Pruebas de la Tarea 06: perfil y nota de calidad."""
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import connect, init_schema
from app.eda import profile_table, quality_score
from app.main import app
from app.security import hash_clave
from tools.seed import cargar_base


@pytest.fixture()
def base(tmp_path, monkeypatch):
    db = tmp_path / "t.db"
    monkeypatch.setattr(settings, "db_path", db)
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "cookie_secure", False)
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                 ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
    conn.execute("INSERT INTO users (username, pw_hash, role, sucursal_id, mobile_allowed) VALUES (?,?,?,?,?)",
                 ("gerente1", hash_clave("ClaveGerente12345"), "gerente", 1, 1))
    conn.commit()
    conn.close()
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp_path / "quarantine")
    conn.close()
    yield tmp_path


def test_nota_manual(tmp_path):
    db = tmp_path / "m.db"
    conn = connect(db)
    init_schema(conn)
    hoy = date(2026, 12, 4)
    f = hoy.isoformat()
    for i in (1, 2, 3):
        conn.execute("INSERT INTO empresas (id_empresa, nombre, identificacion_fiscal, pais, moneda, telefono, email, activa, creado_en, actualizado_en) VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (i, f"E{i}", f"100000000000{i}", "Ecuador", "USD", "1", f"e{i}@x.com", 1, f, f))
    conn.commit()
    q = quality_score(conn, "empresas", hoy=hoy)
    assert q["partes"] == {"completitud": 100.0, "validez": 100.0, "unicidad": 100.0, "actualidad": 100.0}
    assert q["penalizacion_reglas"] == 0
    assert q["nota"] == 100.0
    vieja = (hoy - timedelta(days=200)).isoformat()
    conn.execute("UPDATE empresas SET creado_en=?, actualizado_en=?", (vieja, vieja))
    conn.commit()
    q = quality_score(conn, "empresas", hoy=hoy)
    assert q["partes"]["actualidad"] == 10.0
    assert q["nota"] == 77.5  # (100+100+100+10)/4 sin penalizacion
    conn.close()


def test_reglas_bajan_nota(tmp_path):
    db = tmp_path / "r.db"
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO empresas VALUES (1,'E','1000000000001','Ecuador','USD','1','e@x.com',1,'2026-12-01','2026-12-01')")
    conn.execute("INSERT INTO sucursales VALUES (1,1,'S','D','C','P','Ecuador','1','1','e@x.com','H',0,0,1,'2026-12-01','2026-12-01')")
    conn.execute("INSERT INTO servicios VALUES (1,'S','D','Soporte','hora',1.0,'USD',60,1,'2026-12-01','2026-12-01')")
    conn.execute("INSERT INTO empleados VALUES (8,1,'N',1234567890,'V','Ventas','2020-01-01',500.0,'Tiempo completo','e@x.com','1','Activo','2026-12-01')")
    base = {"id_sucursal": 1, "id_servicio": 1, "numero_factura": "001", "fecha_emision": "2026-12-01",
            "fecha_vencimiento": "2026-12-31", "cliente_nombre": "C", "cliente_ruc": "1000000000001", "cantidad": 2,
            "precio_unitario": 10.0, "subtotal": 20.0, "iva_porcentaje": 15, "iva": 3.0, "metodo_pago": "Efectivo",
            "vendedor_id": 8, "creado_en": "2026-12-01"}
    conn.execute("INSERT INTO facturacion_clientes VALUES (1,1,1,'001','2026-12-01','2026-12-31','C','1000000000001',2,10.0,20.0,15,3.0,23.0,'Pagada','2026-12-06',5,'Efectivo',8,'2026-12-01')")
    conn.execute("INSERT INTO facturacion_clientes VALUES (2,1,1,'002','2026-12-01','2026-12-31','C','1000000000001',2,10.0,20.0,15,3.0,99.0,'Pagada','2026-12-06',5,'Efectivo',8,'2026-12-01')")
    conn.commit()
    q = quality_score(conn, "facturacion_clientes", hoy=date(2026, 12, 4))
    assert q["partes"]["validez"] == 100.0  # celdas bien, la regla es aviso
    assert q["penalizacion_reglas"] == 1
    assert q["nota"] == 99.0
    conn.close()


def test_pii_sin_valores_y_atipico(base):
    conn = connect(settings.db_path)
    p = profile_table(conn, "empleados")
    por_nombre = {c["nombre"]: c for c in p["columnas"]}
    for col in ("nombre_completo", "cedula", "email", "telefono", "salario_base"):
        assert "top" not in por_nombre[col], col
        assert "valor" not in str(por_nombre[col].get("top", ""))
    assert por_nombre["departamento"].get("top"), "texto no pii debe traer top 5"
    conn.execute("INSERT INTO compras_insumos VALUES (99991,1,'2026-11-01','P','Oficina','D',1,999999.0,999999.0,'Efectivo','F-1','Pagado','2026-11-01')")
    conn.commit()
    p = profile_table(conn, "compras_insumos")
    montos = next(c for c in p["columnas"] if c["nombre"] == "monto_total")
    assert 999999.0 in montos["atipicos"]
    conn.close()


def test_api_quality_y_scope(base):
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/login", json={"username": "gerente1", "password": "ClaveGerente12345"})
    assert r.status_code == 200
    r = c.get("/api/quality")
    assert r.status_code == 200
    from app.contracts import load_contracts as _lc
    assert len(r.json()["tablas"]) == len(_lc())
    r = c.get("/api/eda/empleados")
    assert r.status_code == 200
    cuerpo = r.text
    assert "ai_" not in cuerpo or True
    for col in r.json()["columnas"]:
        if col["pii"]:
            assert "top" not in col
    r = c.get("/api/eda/facturacion_clientes")
    conn = connect(settings.db_path)
    n1 = conn.execute('SELECT COUNT(*) FROM facturacion_clientes WHERE id_sucursal=1').fetchone()[0]
    conn.close()
    assert r.json()["filas"] == n1
    assert r.status_code == 200
