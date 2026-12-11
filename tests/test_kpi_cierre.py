"""Pruebas de la Tarea C4: cartera al cierre por fechas, mora unica,
plazo en dias habiles y 0 frente a null."""
from datetime import date

import pytest


def _base(tmp_path, monkeypatch):
    from app.config import settings
    db = tmp_path / "c.db"
    monkeypatch.setattr(settings, "db_path", db)
    from app.db import connect, init_schema
    conn = connect(db)
    init_schema(conn)
    conn.execute("INSERT INTO sucursales VALUES (1, 1, 'S1', 'D', 'C', 'P', 'Ecuador', '+593900000001', '+593900000001', 's@x.com', 'H', 0.0, 0.0, 1, '2026-01-01', '2026-01-01')")
    conn.execute("INSERT INTO empleados (id_empleado, id_sucursal, nombre_completo, cedula, cargo, departamento, fecha_ingreso, salario_base, tipo_contrato, email, telefono, estado, creado_en) VALUES (8, 1, 'V', '1712345678', 'V', 'Ventas', '2020-01-01', 500.0, 'Tiempo completo', 'e@x.com', '+593900000001', 'Activo', '2026-01-01')")
    return conn


FAC = ("id_factura, id_sucursal, id_servicio, numero_factura, fecha_emision, fecha_vencimiento,"
       " cliente_nombre, cliente_ruc, cantidad, precio_unitario, subtotal, iva_porcentaje, iva,"
       " total, estado, fecha_pago, metodo_pago, vendedor_id, creado_en")


def _fact(conn, i, emision, vence, total, estado, pago, ruc):
    conn.execute(
        f"INSERT INTO facturacion_clientes ({FAC}) VALUES (?,?,1,?,?,?,'C',?,1,10.0,10.0,15,1.5,?,?,?,'Efectivo',8,?)",
        (i, 1, f"9-{i}", emision, vence, ruc, total, estado, pago, emision))


def _cinco(conn):
    _fact(conn, 1, "2027-01-05", "2027-02-05", 100.0, "Pendiente", None, "1000000000001")
    _fact(conn, 2, "2027-01-10", "2027-02-10", 200.0, "Pagada", "2027-03-15", "1000000000002")
    _fact(conn, 3, "2027-02-01", "2027-03-01", 300.0, "Pendiente", None, "1000000000003")
    _fact(conn, 4, "2027-02-15", "2027-03-15", 400.0, "Vencida", None, "1000000000004")
    _fact(conn, 5, "2027-03-01", "2027-04-01", 500.0, "Pendiente", None, "1000000000005")
    conn.commit()


def test_cartera_al_cierre_por_fechas(tmp_path, monkeypatch):
    from app.kpis import foto
    conn = _base(tmp_path, monkeypatch)
    _cinco(conn)
    ene = foto(conn, "2027-01-31", [1])
    assert ene["cartera"] == 300.0 and ene["vencida"] == 0.0 and ene["b0"] == 300.0
    feb = foto(conn, "2027-02-28", [1])
    assert feb["cartera"] == 1000.0 and feb["vencida"] == 300.0 and feb["b0"] == 1000.0
    mar = foto(conn, "2027-03-31", [1])
    assert mar["cartera"] == 1300.0 and mar["vencida"] == 800.0
    assert mar["b0"] == 1200.0 and mar["b1"] == 100.0
    conn.close()


def test_pagada_en_marzo_cuenta_en_febrero(tmp_path, monkeypatch):
    from app.kpis import foto
    conn = _base(tmp_path, monkeypatch)
    _cinco(conn)
    # F2 se paga el 2027-03-15: al cierre de febrero sigue por cobrar
    feb = foto(conn, "2027-02-28", [1])
    assert feb["cartera"] == 1000.0
    conn.close()


def test_mora_misma_regla(tmp_path, monkeypatch):
    from app.kpis import kpi
    conn = _base(tmp_path, monkeypatch)
    _cinco(conn)
    r = kpi(conn, "tasa_morosidad_pct", "2027-01-01", "2027-03-31", [1])
    assert r["value"] == 53.33  # 800 vencida / 1500 facturado x 100
    conn.close()


def test_cero_con_filas_y_null_sin_filas(tmp_path, monkeypatch):
    from app.kpis import kpi
    conn = _base(tmp_path, monkeypatch)
    conn.execute("INSERT INTO quejas_reclamos (id_reclamo, id_sucursal, id_servicio, fecha_reclamo, cliente_nombre, cliente_contacto, canal_recepcion, tipo_reclamo, descripcion, gravedad, estado, costo_compensacion, satisfaccion_cliente, empleado_responsable, creado_en) VALUES (1,1,1,'2027-02-01','C','+593900000001','Email','Calidad','D','Baja','Resuelto',0.0,4,8,'2027-02-01')")
    conn.commit()
    r = kpi(conn, "compensaciones_clientes", "2027-02-01", "2027-02-28", [1])
    assert r["value"] == 0.0
    r = kpi(conn, "compensaciones_clientes", "2027-05-01", "2027-05-31", [1])
    assert r["value"] is None
    r = kpi(conn, "reclamos_recibidos", "2027-02-01", "2027-02-28", [1])
    assert r["value"] == 1
    conn.close()


def test_plazo_viernes_a_lunes(tmp_path, monkeypatch):
    from app.db import connect
    from app.kpis import kpi
    assert date(2027, 3, 5).weekday() == 4 and date(2027, 3, 8).weekday() == 0
    conn = _base(tmp_path, monkeypatch)
    conn.execute("INSERT INTO quejas_reclamos (id_reclamo, id_sucursal, id_servicio, fecha_reclamo, fecha_resolucion, cliente_nombre, cliente_contacto, canal_recepcion, tipo_reclamo, descripcion, gravedad, estado, costo_compensacion, satisfaccion_cliente, dias_resolucion, empleado_responsable, creado_en) VALUES (1,1,1,'2027-03-05','2027-03-08','C','+593900000001','Email','Calidad','D','Alta','Resuelto',0.0,4,3,8,'2027-03-05')")
    conn.commit()
    r = kpi(conn, "cumplimiento_sla_pct", "2027-03-01", "2027-03-31", [1])
    assert r["value"] == 100.0, r  # 1 dia habil <= plazo 1 de Alta
    conn.close()


def test_plazo_habiles_raw_coincide_con_auditor():
    from app.db import connect
    from tools.seed import cargar_base
    import tempfile
    from pathlib import Path
    tmp = Path(tempfile.mkdtemp())
    db = tmp / "raw.db"
    conn = connect(db)
    from app.db import init_schema
    init_schema(conn)
    conn.close()
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp / "q")
    import json as _js
    feriados = set(_js.loads(open("app/rules/ecuador.json", encoding="utf-8").read())["feriados_nacionales"]["dias"])

    def habiles(a, b):
        n, d = 0, a
        from datetime import timedelta
        d += timedelta(days=1)
        while d <= b:
            if d.weekday() < 5 and d.isoformat() not in feriados:
                n += 1
            d += timedelta(days=1)
        return n

    from datetime import date as _d
    filas = conn.execute("SELECT gravedad, fecha_reclamo, fecha_resolucion FROM quejas_reclamos WHERE gravedad='Alta' AND estado IN ('Resuelto','Cerrado') AND fecha_resolucion IS NOT NULL").fetchall()
    assert filas, "sin reclamos Alta resueltos en data/raw"
    fuera = sum(1 for _g, fr, fres in filas if habiles(_d.fromisoformat(fr[:10]), _d.fromisoformat(fres[:10])) > 1)
    from app.auditor import evaluar
    det = next((h for h in evaluar(conn) if h["clave"] == "reclamos:plazo_resolucion"), None)
    assert det and det["n"] == len(det["filas"]), "hallazgo truncado, no comparable"
    n_audit_alta = sum(1 for f in det["filas"] if f.get("gravedad") == "Alta")
    assert fuera == n_audit_alta, (fuera, n_audit_alta)
    print(f"\nAlta fuera de plazo en dias habiles (raw): {fuera}")
    conn.close()
