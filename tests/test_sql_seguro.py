"""30 casos del validador seguro (Tarea CH3)."""
from app.contracts import load_contracts
from app.sql_seguro import con_scope, tablas_y_alias, valida_sql

C = load_contracts()
ADMIN = {"role": "admin", "username": "admin"}
ANA = {"role": "analista", "username": "ana"}


def test_aceptados():
    casos = [
        "SELECT numero_factura, total FROM facturacion_clientes",
        "SELECT COUNT(*) AS total FROM facturacion_clientes",
        "SELECT COUNT(*) AS vencidas FROM facturacion_clientes WHERE estado = 'Vencida'",
        "SELECT ROUND(SUM(total), 2) AS total FROM facturacion_clientes",
        "SELECT strftime('%Y-%m', fecha_emision) AS mes, SUM(total) FROM facturacion_clientes GROUP BY mes",
        "SELECT CASE WHEN estado = 'Vencida' THEN 1 ELSE 0 END AS es FROM facturacion_clientes",
        "SELECT s.nombre AS sucursal, COUNT(*) AS n FROM facturacion_clientes f JOIN sucursales s ON f.id_sucursal = s.id_sucursal GROUP BY s.nombre",
        "SELECT estado, COUNT(*) AS n FROM quejas_reclamos GROUP BY estado HAVING COUNT(*) > 1",
        "SELECT UPPER(cliente_nombre) AS c FROM facturacion_clientes",
        "SELECT COALESCE(fecha_pago, fecha_emision) AS f FROM facturacion_clientes",
        "SELECT SUBSTR(numero_factura, 1, 3) AS p FROM facturacion_clientes",
        "SELECT AVG(satisfaccion_cliente) AS s FROM quejas_reclamos WHERE estado = 'Cerrado'",
        "SELECT LENGTH(proveedor) AS l FROM compras_insumos",
        "SELECT TRIM(proveedor) AS p FROM compras_insumos",
        "SELECT date(fecha_emision) AS d FROM facturacion_clientes WHERE total > 100 ORDER BY d LIMIT 10",
    ]
    for sql in casos:
        ok, _ = valida_sql(sql, ADMIN, C)
        assert ok, sql


def test_rechazados():
    casos = [
        "DROP TABLE facturacion_clientes",
        "DELETE FROM empleados",
        "UPDATE empleados SET estado = 'x'",
        "SELECT numero_factura FROM facturacion_clientes; DELETE FROM x",
        "SELECT * FROM empleados",
        "SELECT numero_factura, * FROM facturacion_clientes",
        "SELECT * FROM sqlite_master",
        "SELECT sql FROM sqlite_master",
        "SELECT username FROM users",
        "SELECT cedula FROM empleados",
        "SELECT nombre_completo, cedula FROM empleados",
        "SELECT LOWER(cedula) FROM empleados",
        "SELECT * FROM facturacion_clientes WHERE id_sucursal = 1",
        "INSERT INTO empleados (id_empleado) VALUES (1)",
        "SELECT numero_factura FROM facturacion_clientes WHERE id_sucursal = :id_sucursal",
    ]
    roles = [ADMIN, ADMIN, ADMIN, ADMIN, ADMIN, ADMIN, ADMIN, ADMIN, ADMIN,
             ANA, ANA, ANA, ADMIN, ADMIN, ADMIN]
    for sql, rol in zip(casos, roles):
        ok, motivo = valida_sql(sql, rol, C)
        assert not ok, sql


def test_filtro_or_no_fuga(tmp_path):
    from app.db import connect, init_schema
    from tools.seed import cargar_base
    from app.chat_routes import ejecuta_ro
    db = tmp_path / "f.db"
    conn = connect(db)
    init_schema(conn)
    conn.close()
    conn = connect(db)
    cargar_base(conn, quar_dir=tmp_path / "q")
    conn.close()
    # Gerente sucursal 1 con OR malicioso: solo cifras de la 1.
    sql = "SELECT COUNT(*), SUM(total) FROM facturacion_clientes WHERE id_sucursal = 2 OR id_sucursal > 0"
    ok, norm = valida_sql(sql, {"role": "gerente"}, C)
    assert ok
    final, params = con_scope(norm + " LIMIT 200", [1], C)
    assert "WHERE (" in final and "id_sucursal IN" in final
    cols, filas = ejecuta_ro(str(db), final, params)
    assert filas[0]["COUNT(*)"] == 69, filas
    assert round(float(filas[0]["SUM(total)"]), 2) == 41456.25, filas


def test_tablas_y_alias():
    assert tablas_y_alias("SELECT a FROM facturacion_clientes f JOIN sucursales s ON f.id_sucursal = s.id_sucursal") == [
        ("facturacion_clientes", "f"), ("sucursales", "s")]
