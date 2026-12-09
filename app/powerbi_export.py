"""Exportacion para Power BI: modelo en estrella en CSV o XLSX, sin columnas restricted.

Por que archivos y no la base directa: Power BI Desktop lee CSV y Excel sin
instalar nada (SQLite exige un ODBC de terceros). Ademas, quien abre el .db
se salta el login, los roles y el enmascarado; estos archivos ya respetan los
permisos porque nunca incluyen columnas restricted (cedula, RUC, salario
individual, correo, telefono, contacto del cliente, nombre de empleado ni
justificaciones). Esta razon tambien esta en el LEEME.
"""
import csv
import hashlib
import json
import shutil
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app.config import settings
from app.exporta import protege

# America/Guayaquil no tiene horario de verano: UTC-5 fijo.
GUAYAQUIL = timezone(timedelta(hours=-5), "America/Guayaquil")

# Tablas en orden de escritura: primero dimensiones, luego hechos.
ORDEN = ["dim_tiempo", "dim_sucursal", "dim_servicio", "dim_empleado", "dim_cliente",
         "fact_ventas", "fact_gastos_basicos", "fact_mantenimiento", "fact_asistencia",
         "fact_reclamos", "fact_compras", "fact_nomina", "fact_inventario_snapshot",
         "fact_kpi_mensual"]


def cliente_sk(ruc: int | str, sal: str) -> str:
    """Id estable del cliente: hash con sal, con guiones para que ningun
    lector lo confunda con un numero largo."""
    digesto = hashlib.sha256(f"{ruc}|{sal}".encode("utf-8")).hexdigest()
    return "C" + digesto[:3] + "-" + digesto[3:7] + "-" + digesto[7:11] + "-" + digesto[11:15]


def es_prueba(conn) -> bool:
    """True si la base contiene datos de prueba (bandera de tools/seed.py y de cargas)."""
    try:
        fila = conn.execute("SELECT valor FROM _meta WHERE clave='test_data'").fetchone()
        return bool(fila and str(fila[0]) == "1")
    except Exception:
        return False


def _meses(conn) -> list[str]:
    """Periodos AAAA-MM presentes en cualquier tabla con fecha."""
    sacos: set[str] = set()
    consultas = [
        "SELECT DISTINCT substr(fecha_emision,1,7) FROM facturacion_clientes WHERE fecha_emision IS NOT NULL",
        "SELECT DISTINCT periodo FROM servicios_basicos WHERE periodo IS NOT NULL",
        "SELECT DISTINCT substr(fecha_inicio,1,7) FROM eventos_mantenimiento WHERE fecha_inicio IS NOT NULL",
        "SELECT DISTINCT substr(fecha_compra,1,7) FROM compras_insumos WHERE fecha_compra IS NOT NULL",
        "SELECT DISTINCT substr(fecha_reclamo,1,7) FROM quejas_reclamos WHERE fecha_reclamo IS NOT NULL",
        "SELECT DISTINCT substr(fecha,1,7) FROM asistencia_personal WHERE fecha IS NOT NULL",
    ]
    for sql in consultas:
        try:
            for (m,) in conn.execute(sql):
                if m and len(str(m)) == 7:
                    sacos.add(str(m))
        except Exception:
            pass
    return sorted(sacos)


def _sucursales(conn, scope: list[int] | None) -> list[int]:
    filas = conn.execute("SELECT id_sucursal FROM sucursales ORDER BY id_sucursal").fetchall()
    todas = [int(r[0]) for r in filas]
    if scope is None:
        return todas
    pedido = set(scope)
    return [s for s in todas if s in pedido]


def _agrupa(conn, sql: str, params: list) -> dict:
    """Agrupa filas (periodo, sucursal) -> resto de columnas."""
    out: dict[tuple[str, int], tuple] = {}
    for r in conn.execute(sql, params):
        out[(str(r[0]), int(r[1]))] = tuple(r[2:])
    return out


def datos_tablas(conn, scope: list[int] | None, sal: str) -> dict[str, dict]:
    """Devuelve {tabla: {"columnas": [...], "filas": [[...]]}} ya filtrada por scope."""
    if not sal:
        raise ValueError("Configura POWERBI_SALT primero")
    suc = _sucursales(conn, scope)
    ph = ",".join("?" for _ in suc) if suc else "0"
    par = list(suc)
    meses = _meses(conn)
    out: dict[str, dict] = {}

    out["dim_tiempo"] = {"columnas": ["periodo", "anio", "mes", "trimestre"], "filas": [
        [m, int(m[:4]), int(m[5:7]), (int(m[5:7]) - 1) // 3 + 1] for m in meses]}

    cols_suc, filas_suc = ["id_sucursal", "empresa", "nombre", "ciudad", "provincia", "pais", "horario", "activa"], []
    sql_suc = ("SELECT s.id_sucursal, e.nombre, s.nombre, s.ciudad, s.provincia, s.pais, s.horario, s.activa"
               " FROM sucursales s LEFT JOIN empresas e ON e.id_empresa=s.id_empresa")
    if scope is not None:
        sql_suc = sql_suc + " WHERE id_sucursal IN (" + ph + ")"
        filas_suc = [list(r) for r in conn.execute(sql_suc, par)]
    else:
        filas_suc = [list(r) for r in conn.execute(sql_suc)]
    out["dim_sucursal"] = {"columnas": cols_suc, "filas": filas_suc}

    out["dim_servicio"] = {"columnas": ["id_servicio", "nombre", "descripcion", "categoria", "unidad", "precio_base", "moneda", "activo"],
                           "filas": [list(r) for r in conn.execute(
                               "SELECT id_servicio, nombre, descripcion, categoria, unidad, precio_base, moneda, activo FROM servicios ORDER BY id_servicio")]}

    filas_emp = [list(r) for r in conn.execute(
        "SELECT id_empleado, id_sucursal, cargo, departamento, fecha_ingreso, tipo_contrato, estado FROM empleados ORDER BY id_empleado")]
    if scope is not None:
        filas_emp = [f for f in filas_emp if f[1] in suc]
    hoy = datetime.now(GUAYAQUIL).date()
    for f in filas_emp:
        try:
            ing = date.fromisoformat(str(f[4])[:10])
            f.append(max(0, (hoy.year - ing.year) - (1 if (hoy.month, hoy.day) < (ing.month, ing.day) else 0)))
        except (ValueError, TypeError):
            f.append(None)
    out["dim_empleado"] = {"columnas": ["id_empleado", "id_sucursal", "cargo", "departamento", "fecha_ingreso", "antiguedad_anios", "tipo_contrato", "estado"],
                           "filas": filas_emp}

    pares = conn.execute("SELECT DISTINCT cliente_ruc, cliente_nombre FROM facturacion_clientes ORDER BY cliente_nombre").fetchall()
    conn.execute("CREATE TABLE IF NOT EXISTS powerbi_cliente_map (ruc TEXT PRIMARY KEY, sk TEXT NOT NULL)")
    for ruc, _nom in pares:
        conn.execute("INSERT OR IGNORE INTO powerbi_cliente_map (ruc, sk) VALUES (?,?)", (ruc, cliente_sk(ruc, sal)))
    mapa = {r[0]: r[1] for r in conn.execute("SELECT ruc, sk FROM powerbi_cliente_map")}
    filas_cli = [[mapa[r[0]], r[1]] for r in pares]
    out["dim_cliente"] = {"columnas": ["cliente_sk", "cliente_nombre"], "filas": filas_cli}

    cols_v = ["id_factura", "id_sucursal", "id_servicio", "cliente_sk", "numero_factura", "fecha_emision",
              "fecha_vencimiento", "cantidad", "precio_unitario", "subtotal", "iva_porcentaje", "iva", "total",
              "estado", "fecha_pago", "dias_cobro", "metodo_pago", "vendedor_id"]
    sql_v = ("SELECT id_factura, id_sucursal, id_servicio, cliente_ruc, numero_factura, fecha_emision, fecha_vencimiento,"
             " cantidad, precio_unitario, subtotal, iva_porcentaje, iva, total, estado, fecha_pago, dias_cobro, metodo_pago, vendedor_id"
             " FROM facturacion_clientes")
    if scope is not None:
        sql_v = sql_v + " WHERE id_sucursal IN (" + ph + ")"
        filas_v = [list(r) for r in conn.execute(sql_v, par)]
    else:
        filas_v = [list(r) for r in conn.execute(sql_v)]
    for f in filas_v:
        f[3] = mapa.get(f[3])
    out["fact_ventas"] = {"columnas": cols_v, "filas": filas_v}

    cols_sb = ["id_registro", "id_sucursal", "tipo_servicio", "periodo", "anio", "mes", "consumo", "unidad",
               "tarifa_unitaria", "monto_total", "estado", "fecha_pago", "observaciones"]
    sql_sb = ("SELECT id_registro, id_sucursal, tipo_servicio, periodo, \"año\" AS anio, mes, consumo, unidad, tarifa_unitaria,"
              " monto_total, estado, fecha_pago, observaciones FROM servicios_basicos")
    if scope is not None:
        sql_sb = sql_sb + " WHERE id_sucursal IN (" + ph + ")"
        filas_sb = [list(r) for r in conn.execute(sql_sb, par)]
    else:
        filas_sb = [list(r) for r in conn.execute(sql_sb)]
    out["fact_gastos_basicos"] = {"columnas": cols_sb, "filas": filas_sb}

    cols_m = ["id_evento", "id_sucursal", "tipo_evento", "categoria", "descripcion", "fecha_inicio", "fecha_fin",
              "horas_parado", "costo_mano_obra", "costo_materiales", "costo_total", "proveedor", "cubrimiento_seguro",
              "gravedad", "estado", "observaciones"]
    sql_m = ("SELECT id_evento, id_sucursal, tipo_evento, categoria, descripcion, fecha_inicio, fecha_fin, horas_parado,"
             " costo_mano_obra, costo_materiales, costo_total, proveedor, cubrimiento_seguro, gravedad, estado, observaciones"
             " FROM eventos_mantenimiento")
    if scope is not None:
        sql_m = sql_m + " WHERE id_sucursal IN (" + ph + ")"
        filas_m = [list(r) for r in conn.execute(sql_m, par)]
    else:
        filas_m = [list(r) for r in conn.execute(sql_m)]
    out["fact_mantenimiento"] = {"columnas": cols_m, "filas": filas_m}

    cols_a = ["id_asistencia", "id_empleado", "id_sucursal", "fecha", "dia_semana", "tipo_jornada", "estado",
              "hora_entrada", "hora_salida", "horas_programadas", "horas_trabajadas", "horas_extra", "horas_ausencia",
              "minutos_tardanza", "es_feriado", "observaciones"]
    sql_a = ("SELECT id_asistencia, id_empleado, id_sucursal, fecha, dia_semana, tipo_jornada, estado, hora_entrada,"
             " hora_salida, horas_programadas, horas_trabajadas, horas_extra, horas_ausencia, minutos_tardanza,"
             " es_feriado, observaciones FROM asistencia_personal")
    if scope is not None:
        sql_a = sql_a + " WHERE id_sucursal IN (" + ph + ")"
        filas_a = [list(r) for r in conn.execute(sql_a, par)]
    else:
        filas_a = [list(r) for r in conn.execute(sql_a)]
    out["fact_asistencia"] = {"columnas": cols_a, "filas": filas_a}

    cols_q = ["id_reclamo", "id_sucursal", "id_servicio", "id_evento", "fecha_reclamo", "cliente_nombre",
              "canal_recepcion", "tipo_reclamo", "descripcion", "gravedad", "estado", "fecha_resolucion",
              "dias_resolucion", "solucion_aplicada", "satisfaccion_cliente", "costo_compensacion", "empleado_responsable"]
    sql_q = ("SELECT id_reclamo, id_sucursal, id_servicio, id_evento, fecha_reclamo, cliente_nombre, canal_recepcion,"
             " tipo_reclamo, descripcion, gravedad, estado, fecha_resolucion, dias_resolucion, solucion_aplicada,"
             " satisfaccion_cliente, costo_compensacion, empleado_responsable FROM quejas_reclamos")
    if scope is not None:
        sql_q = sql_q + " WHERE id_sucursal IN (" + ph + ")"
        filas_q = [list(r) for r in conn.execute(sql_q, par)]
    else:
        filas_q = [list(r) for r in conn.execute(sql_q)]
    out["fact_reclamos"] = {"columnas": cols_q, "filas": filas_q}

    cols_c = ["id_compra", "id_sucursal", "fecha_compra", "proveedor", "categoria", "descripcion", "cantidad",
              "precio_unitario", "monto_total", "metodo_pago", "factura_numero", "estado"]
    sql_c = ("SELECT id_compra, id_sucursal, fecha_compra, proveedor, categoria, descripcion, cantidad, precio_unitario,"
             " monto_total, metodo_pago, factura_numero, estado FROM compras_insumos")
    if scope is not None:
        sql_c = sql_c + " WHERE id_sucursal IN (" + ph + ")"
        filas_c = [list(r) for r in conn.execute(sql_c, par)]
    else:
        filas_c = [list(r) for r in conn.execute(sql_c)]
    out["fact_compras"] = {"columnas": cols_c, "filas": filas_c}

    # fact_nomina es una ESTIMACION: salario_base de empleados activos al cierre de cada mes.
    emp_act = [(r[0], str(r[1])[:10], r[2]) for r in conn.execute(
        "SELECT id_sucursal, fecha_ingreso, salario_base FROM empleados WHERE estado='Activo'")]
    if scope is not None:
        emp_act = [e for e in emp_act if e[0] in suc]
    cols_n = ["periodo", "id_sucursal", "empleados_activos", "nomina_mensual_estimada"]
    filas_n = []
    for m in meses:
        fin = m + "-%02d" % monthrange(int(m[:4]), int(m[5:7]))[1]
        por_suc: dict[int, list[float]] = {}
        for s, ing, sal in emp_act:
            if ing <= fin:
                por_suc.setdefault(s, []).append(float(sal or 0))
        for s in suc:
            vals = por_suc.get(s, [])
            filas_n.append([m, s, len(vals), round(sum(vals), 2)])
    out["fact_nomina"] = {"columnas": cols_n, "filas": filas_n}

    snap = hoy.isoformat()[:10]
    cols_i = ["id_equipo", "id_sucursal", "tipo_equipo", "marca", "modelo", "numero_serie", "ubicacion_local",
              "fecha_compra", "costo_compra", "vida_util_meses", "estado", "ultimo_mantenimiento",
              "proximo_mantenimiento", "fecha_snapshot"]
    sql_i = ("SELECT id_equipo, id_sucursal, tipo_equipo, marca, modelo, numero_serie, ubicacion_local, fecha_compra,"
             " costo_compra, vida_util_meses, estado, ultimo_mantenimiento, proximo_mantenimiento FROM inventario_equipos")
    if scope is not None:
        sql_i = sql_i + " WHERE id_sucursal IN (" + ph + ")"
        filas_i = [list(r) + [snap] for r in conn.execute(sql_i, par)]
    else:
        filas_i = [list(r) + [snap] for r in conn.execute(sql_i)]
    out["fact_inventario_snapshot"] = {"columnas": cols_i, "filas": filas_i}

    out["fact_kpi_mensual"] = _kpi_mensual(conn, meses, suc)
    conn.commit()
    return out


def _kpi_mensual(conn, meses: list[str], suc: list[int]) -> dict:
    """Agregados por (periodo, sucursal) con las definiciones de la Tarea 08."""
    ph = ",".join("?" for _ in suc) if suc else "0"
    par = list(suc)
    ing = _agrupa(conn, "SELECT substr(fecha_emision,1,7), id_sucursal, SUM(subtotal), SUM(iva), COUNT(*), SUM(cantidad)"
                        " FROM facturacion_clientes WHERE id_sucursal IN (" + ph + ") GROUP BY 1,2", par)
    sb = _agrupa(conn, "SELECT periodo, id_sucursal, SUM(monto_total) FROM servicios_basicos"
                       " WHERE id_sucursal IN (" + ph + ") GROUP BY 1,2", par)
    mant = _agrupa(conn, "SELECT substr(fecha_inicio,1,7), id_sucursal, SUM(costo_total), SUM(horas_parado), COUNT(*)"
                         " FROM eventos_mantenimiento WHERE id_sucursal IN (" + ph + ") GROUP BY 1,2", par)
    comp = _agrupa(conn, "SELECT substr(fecha_compra,1,7), id_sucursal, SUM(monto_total) FROM compras_insumos"
                         " WHERE id_sucursal IN (" + ph + ") GROUP BY 1,2", par)
    rec = _agrupa(conn, "SELECT substr(fecha_reclamo,1,7), id_sucursal, COUNT(*), SUM(costo_compensacion),"
                        " SUM(CASE WHEN satisfaccion_cliente<>0 THEN satisfaccion_cliente ELSE 0 END),"
                        " SUM(CASE WHEN satisfaccion_cliente<>0 THEN 1 ELSE 0 END)"
                        " FROM quejas_reclamos WHERE id_sucursal IN (" + ph + ") GROUP BY 1,2", par)
    asi = _agrupa(conn, "SELECT substr(fecha,1,7), id_sucursal, SUM(horas_programadas), SUM(horas_trabajadas),"
                        " SUM(horas_extra), SUM(horas_ausencia) FROM asistencia_personal"
                        " WHERE id_sucursal IN (" + ph + ") GROUP BY 1,2", par)
    emp = [(r[0], str(r[1])[:10], float(r[2] or 0)) for r in conn.execute(
        "SELECT id_sucursal, fecha_ingreso, salario_base FROM empleados WHERE estado='Activo'")]
    cols = ["periodo", "id_sucursal", "ingresos_subtotal", "iva_recaudado", "facturas_emitidas", "servicios_prestados",
            "gastos_servicios_basicos", "gastos_mantenimiento", "gastos_insumos", "gastos_nomina",
            "compensaciones_clientes", "gastos_totales", "utilidad_operativa", "margen_operativo_pct",
            "horas_parado", "disponibilidad_pct", "eventos_mantenimiento", "reclamos_recibidos",
            "satisfaccion_promedio", "empleados_activos", "horas_trabajadas", "horas_extra", "ausentismo_pct",
            "ingreso_por_empleado", "costo_por_servicio"]
    filas = []
    for m in meses:
        anio, mes = int(m[:4]), int(m[5:7])
        habiles = sum(1 for d in range(1, monthrange(anio, mes)[1] + 1)
                      if date(anio, mes, d).weekday() < 5)
        fin = m + "-%02d" % monthrange(anio, mes)[1]
        for s in suc:
            v = ing.get((m, s), (0.0, 0.0, 0, 0))
            gsb = (sb.get((m, s), (0.0,))[0]) or 0.0
            gm = mant.get((m, s), (0.0, 0.0, 0))
            gc = (comp.get((m, s), (0.0,))[0]) or 0.0
            q = rec.get((m, s), (0, 0.0, 0.0, 0))
            a = asi.get((m, s), (0.0, 0.0, 0.0, 0.0))
            n_act = [e for e in emp if e[0] == s and e[1] <= fin]
            gn = round(sum(e[2] for e in n_act), 2)
            gt = round(gsb + (gm[0] or 0) + gc + gn + (q[1] or 0), 2)
            ut = round((v[0] or 0) - gt, 2)
            margen = round(ut / v[0] * 100, 2) if v[0] else None
            hab = habiles * 8
            disp = round((hab - (gm[1] or 0)) / hab * 100, 2) if hab else None
            sat = round(q[2] / q[3], 2) if q[3] else None
            aus = round(a[3] / a[0] * 100, 2) if a[0] else None
            ipe = round(v[0] / len(n_act), 2) if (v[0] and n_act) else None
            cps = round(gt / v[3], 2) if (gt and v[3]) else None
            filas.append([m, s, round(v[0] or 0, 2), round(v[1] or 0, 2), v[2], v[3] or 0,
                          round(gsb, 2), round(gm[0] or 0, 2), round(gc, 2), gn, round(q[1] or 0, 2), gt, ut, margen,
                          round(gm[1] or 0, 2), disp, gm[2], q[0], sat, len(n_act),
                          round(a[1] or 0, 2), round(a[2] or 0, 2), aus, ipe, cps])
    return {"columnas": cols, "filas": filas}


def asegura_vistas(conn) -> None:
    """Vistas de solo lectura vw_dim_* y vw_fact_* con las mismas columnas de los CSV."""
    conn.execute("CREATE TABLE IF NOT EXISTS powerbi_cliente_map (ruc TEXT PRIMARY KEY, sk TEXT NOT NULL)")
    vistas = {
        "vw_dim_tiempo": ("periodo, anio, mes, trimestre",
                          "SELECT DISTINCT substr(fecha_emision,1,7) AS periodo, CAST(substr(fecha_emision,1,4) AS INTEGER) AS anio,"
                          " CAST(substr(fecha_emision,6,2) AS INTEGER) AS mes,"
                          " ((CAST(substr(fecha_emision,6,2) AS INTEGER)-1)/3+1) AS trimestre FROM facturacion_clientes"
                          " WHERE fecha_emision IS NOT NULL"),
        "vw_dim_sucursal": ("id_sucursal, empresa, nombre, ciudad, provincia, pais, horario, activa",
                            "SELECT s.id_sucursal, e.nombre AS empresa, s.nombre, s.ciudad, s.provincia, s.pais,"
                            " s.horario, s.activa FROM sucursales s LEFT JOIN empresas e ON e.id_empresa=s.id_empresa"),
        "vw_dim_servicio": ("id_servicio, nombre, descripcion, categoria, unidad, precio_base, moneda, activo",
                            "SELECT id_servicio, nombre, descripcion, categoria, unidad, precio_base, moneda, activo FROM servicios"),
        "vw_dim_empleado": ("id_empleado, id_sucursal, cargo, departamento, fecha_ingreso, antiguedad_anios, tipo_contrato, estado",
                            "SELECT id_empleado, id_sucursal, cargo, departamento, fecha_ingreso,"
                            " CAST((julianday('now')-julianday(fecha_ingreso))/365 AS INTEGER) AS antiguedad_anios,"
                            " tipo_contrato, estado FROM empleados"),
        "vw_dim_cliente": ("cliente_sk, cliente_nombre",
                           "SELECT map.sk AS cliente_sk, f.cliente_nombre FROM"
                           " (SELECT DISTINCT cliente_ruc, cliente_nombre FROM facturacion_clientes) f"
                           " LEFT JOIN powerbi_cliente_map map ON map.ruc=f.cliente_ruc"),
        "vw_fact_ventas": ("id_factura, id_sucursal, id_servicio, cliente_sk, numero_factura, fecha_emision, fecha_vencimiento,"
                           " cantidad, precio_unitario, subtotal, iva_porcentaje, iva, total, estado, fecha_pago, dias_cobro, metodo_pago, vendedor_id",
                           "SELECT f.id_factura, f.id_sucursal, f.id_servicio, map.sk AS cliente_sk, f.numero_factura, f.fecha_emision,"
                           " f.fecha_vencimiento, f.cantidad, f.precio_unitario, f.subtotal, f.iva_porcentaje, f.iva, f.total,"
                           " f.estado, f.fecha_pago, f.dias_cobro, f.metodo_pago, f.vendedor_id FROM facturacion_clientes f"
                           " LEFT JOIN powerbi_cliente_map map ON map.ruc=f.cliente_ruc"),
        "vw_fact_gastos_basicos": ("id_registro, id_sucursal, tipo_servicio, periodo, anio, mes, consumo, unidad,"
                                   " tarifa_unitaria, monto_total, estado, fecha_pago, observaciones",
                                   "SELECT id_registro, id_sucursal, tipo_servicio, periodo, \"año\" AS anio, mes, consumo, unidad,"
                                   " tarifa_unitaria, monto_total, estado, fecha_pago, observaciones FROM servicios_basicos"),
        "vw_fact_mantenimiento": ("id_evento, id_sucursal, tipo_evento, categoria, descripcion, fecha_inicio, fecha_fin,"
                                  " horas_parado, costo_mano_obra, costo_materiales, costo_total, proveedor, cubrimiento_seguro,"
                                  " gravedad, estado, observaciones",
                                  "SELECT id_evento, id_sucursal, tipo_evento, categoria, descripcion, fecha_inicio, fecha_fin,"
                                  " horas_parado, costo_mano_obra, costo_materiales, costo_total, proveedor, cubrimiento_seguro,"
                                  " gravedad, estado, observaciones FROM eventos_mantenimiento"),
        "vw_fact_asistencia": ("id_asistencia, id_empleado, id_sucursal, fecha, dia_semana, tipo_jornada, estado, hora_entrada,"
                               " hora_salida, horas_programadas, horas_trabajadas, horas_extra, horas_ausencia, minutos_tardanza,"
                               " es_feriado, observaciones",
                               "SELECT id_asistencia, id_empleado, id_sucursal, fecha, dia_semana, tipo_jornada, estado, hora_entrada,"
                               " hora_salida, horas_programadas, horas_trabajadas, horas_extra, horas_ausencia, minutos_tardanza,"
                               " es_feriado, observaciones FROM asistencia_personal"),
        "vw_fact_reclamos": ("id_reclamo, id_sucursal, id_servicio, id_evento, fecha_reclamo, cliente_nombre, canal_recepcion,"
                             " tipo_reclamo, descripcion, gravedad, estado, fecha_resolucion, dias_resolucion, solucion_aplicada,"
                             " satisfaccion_cliente, costo_compensacion, empleado_responsable",
                             "SELECT id_reclamo, id_sucursal, id_servicio, id_evento, fecha_reclamo, cliente_nombre, canal_recepcion,"
                             " tipo_reclamo, descripcion, gravedad, estado, fecha_resolucion, dias_resolucion, solucion_aplicada,"
                             " satisfaccion_cliente, costo_compensacion, empleado_responsable FROM quejas_reclamos"),
        "vw_fact_compras": ("id_compra, id_sucursal, fecha_compra, proveedor, categoria, descripcion, cantidad,"
                            " precio_unitario, monto_total, metodo_pago, factura_numero, estado",
                            "SELECT id_compra, id_sucursal, fecha_compra, proveedor, categoria, descripcion, cantidad,"
                            " precio_unitario, monto_total, metodo_pago, factura_numero, estado FROM compras_insumos"),
        "vw_fact_nomina": ("periodo, id_sucursal, empleados_activos, nomina_mensual_estimada",
                           "SELECT a.periodo, a.id_sucursal, COUNT(DISTINCT e.id_empleado) AS empleados_activos,"
                           " COALESCE(SUM(e.salario_base),0) AS nomina_mensual_estimada FROM"
                           " (SELECT DISTINCT substr(fecha,1,7) AS periodo, id_sucursal FROM asistencia_personal) a"
                           " LEFT JOIN empleados e ON e.id_sucursal=a.id_sucursal AND e.estado='Activo'"
                           " AND e.fecha_ingreso<=a.periodo||'-31' GROUP BY 1, 2"),
        "vw_fact_inventario_snapshot": ("id_equipo, id_sucursal, tipo_equipo, marca, modelo, numero_serie, ubicacion_local,"
                                        " fecha_compra, costo_compra, vida_util_meses, estado, ultimo_mantenimiento, proximo_mantenimiento,"
                                        " fecha_snapshot",
                                        "SELECT id_equipo, id_sucursal, tipo_equipo, marca, modelo, numero_serie, ubicacion_local,"
                                        " fecha_compra, costo_compra, vida_util_meses, estado, ultimo_mantenimiento, proximo_mantenimiento,"
                                        " date('now') AS fecha_snapshot FROM inventario_equipos"),
    }
    for nombre, (_cols, sql) in vistas.items():
        conn.execute("DROP VIEW IF EXISTS " + nombre)
        conn.execute("CREATE VIEW " + nombre + " AS " + sql)
    conn.commit()


def _celda(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return repr(round(v, 6))
    if isinstance(v, str):
        return protege(v)
    return v


def _escribe_csv(ruta: Path, columnas: list, filas: list) -> None:
    with ruta.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=",")
        w.writerow(columnas)
        for fila in filas:
            w.writerow([_celda(v) for v in fila])


def _escribe_xlsx(ruta: Path, tablas: dict) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    libro = Workbook()
    libro.remove(libro.active)
    for nombre in ORDEN:
        spec = tablas[nombre]
        base = "".join(c for c in nombre if c.isalnum() or c in " _-")[:31]
        hoja = libro.create_sheet(base)
        hoja.append(spec["columnas"])
        for c in hoja[1]:
            c.font = Font(bold=True, color="FFFFFFFF")
            c.fill = PatternFill("solid", fgColor="FF3A3A3F")
        for fila in spec["filas"]:
            hoja.append([protege(v) if isinstance(v, str) else v for v in fila])
        for idx in range(1, len(spec["columnas"]) + 1):
            hoja.column_dimensions[get_column_letter(idx)].width = 18
        hoja.freeze_panes = "A2"
    libro.save(ruta)


LEEME_ES = """# LEEME Power BI — Branch AI Assistant

Datos ya limpios (el ETL ya está hecho). Power BI Desktop los lee sin instalar nada.

## Por qué archivos y no la base directa
Power BI Desktop lee CSV y Excel sin instalar nada; SQLite exige un controlador
ODBC de terceros. Además, quien abre el archivo .db directamente se salta el
login, los roles y el enmascarado. Estos archivos ya respetan los permisos:
nunca incluyen columnas restricted (cédula, RUC, salario individual, correo,
teléfono, contacto del cliente, nombre de empleado ni justificaciones).

## 7 pasos
1. Abrir Power BI Desktop > Obtener datos > Carpeta (o Texto/CSV por archivo) y
   elegir esta carpeta.
2. Configuración regional en inglés de EE. UU. (para que lea bien el punto
   decimal): Archivo > Opciones > Configuración regional > "Inglés (Estados Unidos)".
3. Crear estas relaciones (arrastrar el campo):
   fact_ventas[id_servicio] -> dim_servicio[id_servicio];
   fact_ventas[id_sucursal] -> dim_sucursal[id_sucursal];
   fact_ventas[cliente_sk] -> dim_cliente[cliente_sk];
   fact_ventas[fecha_emision mes] -> dim_tiempo[periodo] (o la tabla de fechas);
   igual para fact_gastos_basicos[periodo], fact_mantenimiento[fecha_inicio mes],
   fact_compras[fecha_compra mes], fact_reclamos[fecha_reclamo mes],
   fact_asistencia[fecha mes], fact_nomina[periodo], fact_kpi_mensual[periodo].
   Todas las claves de cada hecho existen en su dimensión.
4. Marcar dim_tiempo[periodo] como tabla de fechas (clic derecho > Marcar como tabla de fechas).
5. Cinco medidas DAX de ejemplo (tomadas de las definiciones de KPIs):
   Ingresos = SUM(fact_kpi_mensual[ingresos_subtotal])
   Gastos = SUM(fact_kpi_mensual[gastos_totales])
   Utilidad = [Ingresos] - [Gastos]
   Margen % = DIVIDE([Utilidad], [Ingresos])
   Disponibilidad % = AVERAGE(fact_kpi_mensual[disponibilidad_pct])
6. Actualizar los datos: pedir una exportación nueva y pulsar "Actualizar".
7. Advertencia: la utilidad puede salir muy negativa si faltan facturas
   (los ingresos cargados parecen incompletos frente a los gastos: cobertura
   menor a 0,5). Revisa que estén todas las facturas antes de decidir.

## Diferencias con los documentos del modelo estrella
- Doc 13 ("Desnormalizar empresa en dim_sucursal"): se sigue; dim_sucursal
  trae la columna empresa (nombre). No se traen correo ni teléfono (restricted).
- Doc 13 ("dim_tiempo con feriados precargados"): no se sigue; el grano es
  mensual y los feriados son por día.
- Doc 11 (índice "dim_cliente (cliente_ruc)"): no aplica; el RUC es restricted
  y no se exporta. La búsqueda usa cliente_sk.
- Docs 5.9 y 11 (claves subrogadas periodo_sk, sucursal_sk): no se usan; se
  usan claves naturales (periodo AAAA-MM, id_sucursal) para relacionar sin
  tabla de equivalencias.
- Doc 12 (estructura de archivos dim_*.csv y fact_*.csv): se sigue.
- fact_nomina es una ESTIMACIÓN: columna nomina_mensual_estimada con el
  salario_base de empleados activos al cierre de cada mes. No es la nómina real.
- Las vistas vw_dim_* y vw_fact_* en SQLite tienen las mismas columnas (solo en
  un equipo de confianza y sin login: no las expongas en red).
"""

LEEME_EN = """# Power BI README — Branch AI Assistant

Clean data (ETL already done). Power BI Desktop reads it with nothing to install.

## Why files instead of the database
Power BI Desktop reads CSV and Excel with nothing to install; SQLite needs a
third-party ODBC driver. Also, opening the .db file directly skips login,
roles and masking. These files already respect permissions: they never include
restricted columns (id numbers, tax ids, individual salary, email, phone,
client contact, employee name or notes).

## 7 steps
1. Open Power BI Desktop > Get data > Folder (or Text/CSV per file) and pick
   this folder.
2. Set locale to English (United States) so decimals parse correctly:
   File > Options > Regional settings > "English (United States)".
3. Create these relationships (drag the field):
   fact_ventas[id_servicio] -> dim_servicio[id_servicio];
   fact_ventas[id_sucursal] -> dim_sucursal[id_sucursal];
   fact_ventas[cliente_sk] -> dim_cliente[cliente_sk];
   fact_ventas[fecha_emision month] -> dim_tiempo[periodo] (or the date table);
   same for fact_gastos_basicos[periodo], fact_mantenimiento[fecha_inicio month],
   fact_compras[fecha_compra month], fact_reclamos[fecha_reclamo month],
   fact_asistencia[fecha month], fact_nomina[periodo], fact_kpi_mensual[periodo].
   Every fact key exists in its dimension.
4. Mark dim_tiempo[periodo] as the date table (right click > Mark as date table).
5. Five sample DAX measures (taken from the KPI definitions):
   Revenue = SUM(fact_kpi_mensual[ingresos_subtotal])
   Expenses = SUM(fact_kpi_mensual[gastos_totales])
   Profit = [Revenue] - [Expenses]
   Margin % = DIVIDE([Profit], [Revenue])
   Availability % = AVERAGE(fact_kpi_mensual[disponibilidad_pct])
6. Refresh data: ask for a new export and press "Refresh".
7. Warning: profit may look very negative when invoices are missing
   (loaded revenue looks incomplete compared with expenses: coverage below
   0.5). Check that every invoice was uploaded before deciding.

## Differences from the star-model documents
- Doc 13 ("Denormalize empresa into dim_sucursal"): followed; dim_sucursal
  carries the empresa (name) column. Email and phone are excluded (restricted).
- Doc 13 ("dim_tiempo with preloaded holidays"): not followed; grain is
  monthly and holidays are daily.
- Doc 11 (index "dim_cliente (cliente_ruc)"): not applicable; the tax id is
  restricted and is never exported. Search uses cliente_sk.
- Docs 5.9 and 11 (surrogate keys periodo_sk, sucursal_sk): not used; natural
  keys are used (periodo YYYY-MM, id_sucursal) so relationships need no map.
- Doc 12 (dim_*.csv and fact_*.csv file layout): followed.
- fact_nomina is an ESTIMATE: nomina_mensual_estimada holds the base salary of
  active employees at each month end. It is not the real payroll.
- SQLite views vw_dim_* and vw_fact_* hold the same columns (trusted machine
  only, no login: do not expose them on a network).
"""


def exporta(conn, formato: str = "csv", scope: list[int] | None = None,
            destino_base: Path | None = None) -> dict:
    """Genera la exportación y devuelve el manifiesto. Escribe en temporal y renombra."""
    from app.contracts import load_contracts
    sal = settings.powerbi_salt
    base = Path(destino_base or settings.powerbi_export_dir)
    prueba = es_prueba(conn)
    ahora = datetime.now(GUAYAQUIL).strftime("%Y-%m-%d_%H%M")
    nombre = ahora + ("_PRUEBA" if prueba else "")
    tablas = datos_tablas(conn, scope, sal)
    asegura_vistas(conn)
    tmp = base / (".tmp_" + nombre)
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    archivos: dict[str, dict] = {}
    if formato == "xlsx":
        ruta = tmp / "powerbi_export.xlsx"
        _escribe_xlsx(ruta, tablas)
        archivos[ruta.name] = {"filas": sum(len(t["filas"]) for t in tablas.values()),
                               "sha256": _sha(ruta)}
    else:
        for nombre_tabla in ORDEN:
            ruta = tmp / (nombre_tabla + ".csv")
            _escribe_csv(ruta, tablas[nombre_tabla]["columnas"], tablas[nombre_tabla]["filas"])
            archivos[ruta.name] = {"filas": len(tablas[nombre_tabla]["filas"]),
                                   "sha256": _sha(ruta)}
    (tmp / "LEEME_PowerBI.md").write_text(
        LEEME_ES + "\n\n---\n\n" + LEEME_EN, encoding="utf-8")
    contratos = load_contracts()
    manifiesto = {"fecha": datetime.now(GUAYAQUIL).isoformat(),
                  "contratos_sha": hashlib.sha256(json.dumps(
                      contratos, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
                  "contratos_tablas": len(contratos),
                  "formato": formato,
                  "datos_prueba": prueba,
                  "tablas": archivos,
                  "advertencias": _advertencias(conn)}
    (tmp / "_manifest.json").write_text(
        json.dumps(manifiesto, ensure_ascii=False, indent=2), encoding="utf-8")
    final = base / nombre
    if final.exists():
        shutil.rmtree(final)
    tmp.rename(final)
    ultimo = base / "ultimo"
    if ultimo.exists():
        shutil.rmtree(ultimo)
    shutil.copytree(final, ultimo)
    conn.commit()
    return {"carpeta": str(final), "tablas": archivos, "manifiesto": manifiesto}


def _sha(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


def _advertencias(conn) -> list[str]:
    avisos: list[str] = []
    try:
        ing = conn.execute("SELECT COALESCE(SUM(subtotal),0) FROM facturacion_clientes").fetchone()[0] or 0
        gas = 0.0
        for sql in ("SELECT COALESCE(SUM(monto_total),0) FROM servicios_basicos",
                    "SELECT COALESCE(SUM(costo_total),0) FROM eventos_mantenimiento",
                    "SELECT COALESCE(SUM(monto_total),0) FROM compras_insumos",
                    "SELECT COALESCE(SUM(costo_compensacion),0) FROM quejas_reclamos"):
            gas += conn.execute(sql).fetchone()[0] or 0
        gas += conn.execute("SELECT COALESCE(SUM(salario_base),0) FROM empleados WHERE estado='Activo'").fetchone()[0] or 0
        if gas > 0 and ing / gas < 0.5:
            avisos.append("cobertura de ingresos menor a 0,5: las facturas cargadas parecen incompletas frente a los gastos")
    except Exception:
        pass
    return avisos
