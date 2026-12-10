"""Capa de KPIs: medidas mensuales SQL, agregacion por periodo y semaforo.

Ingresos por fecha_emision, cobranza por fecha_pago, cartera por cobrar al
cierre = emitida y no pagada al cierre (Pendiente + Vencida), vencida al
cierre = por cobrar con vencimiento anterior al cierre.
Nomina estimada con salario_base de activos (sin tabla de nomina).
Satisfaccion ignora 0 (sin calificar). Disponibilidad usa dias Lun-Vie
x 8 h x sucursales activas. Ausentismo exige 50% de dias cubiertos.
Ninguna formula lleva numeros fijos: SBU, IESS y recargos salen de
app/rules/ecuador.json y el IVA de app/rules/iva.json.
"""
import json
import sqlite3
from calendar import monthrange
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.auditor import habiles_entre

REGLAS_PATH = Path(__file__).with_name("kpi_rules.json")
ECUADOR_PATH = Path(__file__).with_name("rules") / "ecuador.json"
IVA_PATH = Path(__file__).with_name("rules") / "iva.json"
CATALOGO_PATH = Path(__file__).with_name("kpi_catalog.json")
AVISO_ES = "Los ingresos cargados parecen incompletos frente a los gastos: revisa que estén todas las facturas"
AVISO_EN = "Loaded revenue looks incomplete compared with expenses: check that all invoices were uploaded"


@lru_cache(maxsize=1)
def reglas() -> dict:
    return json.loads(REGLAS_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def ecuador() -> dict:
    return json.loads(ECUADOR_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def ivas() -> dict:
    return json.loads(IVA_PATH.read_text(encoding="utf-8"))


def sbu(anio: int) -> float:
    return float(ecuador()["sbu_por_anio"][str(anio)])


def divisor_hora() -> float:
    """Divisor de hora_normal desde ecuador.json (salario_base / 240)."""
    import re
    m = re.search(r"/\s*(\d+)", ecuador().get("hora_normal", "/ 240"))
    return float(m.group(1)) if m else 240.0


def factor_extra() -> float:
    """Recargo de hora suplementaria desde ecuador.json (1 + 50/100)."""
    return 1 + float(ecuador().get("recargo_suplementaria_pct", 50)) / 100


def tasa_iva(fecha: str) -> int | None:
    for t in ivas()["tarifas"]:
        if t["desde"] <= fecha[:10] and (t["hasta"] is None or fecha[:10] <= t["hasta"]):
            return t["porcentaje"]
    return None


def otras_tarifas() -> list:
    return list(ivas().get("otras_tarifas_validas", []))


def meses_entre(desde: str, hasta: str) -> list[str]:
    ini = date.fromisoformat(desde[:10])
    fin = date.fromisoformat(hasta[:10])
    out = []
    y, m = ini.year, ini.month
    while (y, m) <= (fin.year, fin.month):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return out


def dias_habiles(mes: str) -> int:
    y, m = int(mes[:4]), int(mes[5:7])
    return sum(1 for d in range(1, monthrange(y, m)[1] + 1) if date(y, m, d).weekday() < 5)


def sucursales_activas(conn: sqlite3.Connection) -> list[int]:
    return [r[0] for r in conn.execute('SELECT id_sucursal FROM sucursales WHERE activa=1')]


def _scope(conn: sqlite3.Connection, pedidas: list[int] | None, permitidas: list[int] | None) -> list[int]:
    if permitidas is not None and pedidas:
        if any(s not in permitidas for s in pedidas):
            raise PermissionError("sucursal fuera de permiso")
        return list(pedidas)
    if pedidas:
        return list(pedidas)
    if permitidas is not None:
        return list(permitidas)
    return [r[0] for r in conn.execute("SELECT id_sucursal FROM sucursales")]


def _in(scope: list[int]) -> tuple[str, list]:
    return ",".join("?" for _ in scope), list(scope)


def medidas(conn: sqlite3.Connection, meses: list[str], scope: list[int]) -> dict[str, dict]:
    """Cantidades base por mes. Claves con 0 cuando no hay filas (el KPI decide null)."""
    ph, par = _in(scope)
    base: dict[str, dict] = {m: {"ing": 0.0, "iva": 0.0, "nfac": 0, "cant": 0, "npag": 0, "dias_sum": 0.0, "dias_n": 0,
                                 "sb": 0.0, "sb_n": 0, "kwh": 0.0, "m3": 0.0, "ev_n": 0, "ev_costo": 0.0, "ev_horas": 0.0,
                                 "com_n": 0, "com_monto": 0.0, "q_n": 0, "comp": 0.0, "sat_sum": 0.0, "sat_n": 0,
                                 "npag_em": 0, "nvenc": 0,
                                 "res_n": 0, "dres_sum": 0.0, "dres_n": 0, "prog": 0.0, "trab": 0.0, "extra": 0.0,
                                 "aus": 0.0, "punt_ok": 0, "punt_base": 0, "tard": 0, "sla_ok": 0, "sla_n": 0,
                                 "iva_ok": 0, "iva_n": 0} for m in meses}
    if not meses or not scope:
        return base
    d0, d1 = meses[0] + "-01", meses[-1] + "-31"

    def agrupa(sql: str, fecha: str, campos: str, tabla: str, extra: str = ""):
        q = (f'SELECT substr("{fecha}",1,7) AS m, {campos} FROM "{tabla}" '
             f'WHERE "{fecha}" BETWEEN ? AND ? AND id_sucursal IN ({ph}) {extra} GROUP BY m')
        for r in conn.execute(q, [d0, d1] + par):
            if r[0] in base:
                yield r

    for m, n, s, iv, c in agrupa("", "fecha_emision", "COUNT(*), SUM(subtotal), SUM(iva), SUM(cantidad)", "facturacion_clientes"):
        base[m].update(nfac=n, ing=s or 0, iva=iv or 0, cant=c or 0)
    for m, n in agrupa("", "fecha_emision", "COUNT(*)", "facturacion_clientes", "AND estado='Pagada'"):
        base[m]["npag_em"] = n
    for m, n in agrupa("", "fecha_emision", "COUNT(*)", "facturacion_clientes", "AND estado='Vencida'"):
        base[m]["nvenc"] = n
    for m, n, ds, dn in agrupa("", "fecha_pago", "COUNT(*), SUM(dias_cobro), COUNT(dias_cobro)", "facturacion_clientes", "AND estado='Pagada'"):
        base[m].update(npag=n, dias_sum=ds or 0, dias_n=dn or 0)
    if meses and scope:
        pm = [meses[0], meses[-1]] + par
        for m, s, n in conn.execute(f'SELECT periodo, SUM(monto_total), COUNT(*) FROM servicios_basicos WHERE periodo BETWEEN ? AND ? AND id_sucursal IN ({ph}) GROUP BY periodo', pm):
            if m in base:
                base[m]["sb"] = s or 0
                base[m]["sb_n"] = n or 0
        for m, k in conn.execute(f'SELECT periodo, SUM(consumo) FROM servicios_basicos WHERE periodo BETWEEN ? AND ? AND id_sucursal IN ({ph}) AND unidad=\'kWh\' GROUP BY periodo', pm):
            if m in base:
                base[m]["kwh"] = k or 0
        for m, w in conn.execute(f'SELECT periodo, SUM(consumo) FROM servicios_basicos WHERE periodo BETWEEN ? AND ? AND id_sucursal IN ({ph}) AND unidad=\'m3\' GROUP BY periodo', pm):
            if m in base:
                base[m]["m3"] = w or 0
    for m, n, c, h in agrupa("", "fecha_inicio", "COUNT(*), SUM(costo_total), SUM(horas_parado)", "eventos_mantenimiento"):
        base[m].update(ev_n=n, ev_costo=c or 0, ev_horas=h or 0)
    for m, n, s in agrupa("", "fecha_compra", "COUNT(*), SUM(monto_total)", "compras_insumos"):
        base[m].update(com_n=n, com_monto=s or 0)
    for m, n, c, ss, sn in agrupa("", "fecha_reclamo", "COUNT(*), SUM(costo_compensacion), SUM(satisfaccion_cliente), SUM(CASE WHEN satisfaccion_cliente<>0 THEN 1 ELSE 0 END)", "quejas_reclamos"):
        sc = conn.execute(f'SELECT SUM(CASE WHEN satisfaccion_cliente<>0 THEN satisfaccion_cliente ELSE 0 END) FROM quejas_reclamos WHERE substr(fecha_reclamo,1,7)=? AND id_sucursal IN ({ph})', [m] + par).fetchone()[0]
        base[m].update(q_n=n, comp=c or 0, sat_sum=sc or 0, sat_n=sn or 0)
    for m, n, ds, dn in agrupa("", "fecha_reclamo", "COUNT(*), SUM(dias_resolucion), COUNT(dias_resolucion)", "quejas_reclamos", "AND estado IN ('Resuelto','Cerrado') AND dias_resolucion IS NOT NULL"):
        base[m].update(res_n=n, dres_sum=ds or 0, dres_n=dn or 0)
    for m, pg, tb, ex, au in agrupa("", "fecha", "SUM(horas_programadas), SUM(horas_trabajadas), SUM(horas_extra), SUM(horas_ausencia)", "asistencia_personal"):
        base[m].update(prog=pg or 0, trab=tb or 0, extra=ex or 0, aus=au or 0)
    for m, ok, bs in agrupa("", "fecha", "SUM(CASE WHEN estado='Presente' AND minutos_tardanza<=5 THEN 1 ELSE 0 END), SUM(CASE WHEN estado IN ('Presente','Tardanza') THEN 1 ELSE 0 END)", "asistencia_personal"):
        base[m].update(punt_ok=ok or 0, punt_base=bs or 0)
    for m, n in agrupa("", "fecha", "COUNT(*)", "asistencia_personal", "AND estado='Tardanza'"):
        base[m]["tard"] = n
    for r in conn.execute(f'SELECT substr(fecha_reclamo,1,7) AS m, gravedad, fecha_reclamo, fecha_resolucion FROM quejas_reclamos WHERE fecha_reclamo BETWEEN ? AND ? AND id_sucursal IN ({ph}) AND estado IN (\'Resuelto\',\'Cerrado\') AND fecha_resolucion IS NOT NULL', [d0, d1] + par):
        if r[0] in base:
            plazo = {"Alta": 1, "Media": 2, "Baja": 3}.get(r[1], 3)
            try:
                a = date.fromisoformat(r[2][:10])
                b = date.fromisoformat(r[3][:10])
                dias = habiles_entre(a, b)
                base[r[0]]["sla_n"] += 1
                if dias <= plazo:
                    base[r[0]]["sla_ok"] += 1
            except ValueError:
                pass
    for r in conn.execute(f'SELECT substr(fecha_emision,1,7) AS m, fecha_emision, iva_porcentaje FROM facturacion_clientes WHERE fecha_emision BETWEEN ? AND ? AND id_sucursal IN ({ph})', [d0, d1] + par):
        if r[0] in base:
            base[r[0]]["iva_n"] += 1
            esp = tasa_iva(r[1])
            if r[2] == esp or r[2] in otras_tarifas():
                base[r[0]]["iva_ok"] += 1
    return base


def foto(conn: sqlite3.Connection, ref: str, scope: list[int]) -> dict:
    """Foto a fecha de referencia (cierre): cartera, equipos, empleados, backlog.
    Cartera por cobrar al cierre = emitida y no pagada al cierre (Pendiente +
    Vencida por fechas, sin mirar el estado de hoy). Vencida al cierre = por
    cobrar con vencimiento anterior al cierre."""
    ph, par = _in(scope) if scope else ("0", [])
    vacio = dict(cartera=0.0, vencida=0.0, b0=0.0, b1=0.0, b2=0.0, b3=0.0, emitidas=0,
                 eq_total=0, eq_venc=0, eq_prox=0, emp_act=0, nomina=0.0, bajo_sbu=0,
                 backlog_q=0, backlog_ev=0)
    if not scope:
        return vacio
    cierre = ref[:10]
    cart = vencida = b0 = b1 = b2 = b3 = 0.0
    nfac = 0
    for total, vencimiento, emision, pago in conn.execute(
            f'SELECT total, fecha_vencimiento, fecha_emision, fecha_pago FROM facturacion_clientes WHERE id_sucursal IN ({ph}) AND fecha_emision<=?', par + [ref]):
        nfac += 1
        pago = (pago or "")[:10]
        if pago and pago <= cierre:
            continue  # ya cobrada al cierre (aunque hoy figure pagada o vencida)
        cart += total or 0
        try:
            mora = max(0, (date.fromisoformat(cierre) - date.fromisoformat((vencimiento or "")[:10])).days)
        except (ValueError, TypeError):
            mora = 0
        if vencimiento and vencimiento[:10] < cierre:
            vencida += total or 0
        if mora <= 30:
            b0 += total or 0
        elif mora <= 60:
            b1 += total or 0
        elif mora <= 90:
            b2 += total or 0
        else:
            b3 += total or 0
    eq = conn.execute(f'SELECT fecha_compra, vida_util_meses, proximo_mantenimiento, costo_compra FROM inventario_equipos WHERE id_sucursal IN ({ph})', par).fetchall()
    ev = evp = 0
    vhist = vdep = vlib = 0.0
    for compra, vida, prox, costo in eq:
        try:
            refd = date.fromisoformat(ref[:10])
            edad = (refd.year - date.fromisoformat(compra[:10]).year) * 12 + (refd.month - date.fromisoformat(compra[:10]).month)
        except (ValueError, TypeError):
            continue
        vida = vida or 0
        costo = costo or 0
        vhist += costo
        dep = costo / vida if vida else 0
        vdep += dep
        vlib += max(0.0, costo - edad * dep)
        if edad > vida:
            ev += 1
        if prox and ref[:10] < prox[:10] <= str(refd + timedelta(days=30))[:10]:
            evp += 1
    emp = conn.execute(f'SELECT salario_base, tipo_contrato FROM empleados WHERE id_sucursal IN ({ph}) AND estado=\'Activo\'', par).fetchall()
    anio = int(ref[:4])
    try:
        umbral = sbu(anio)
    except KeyError:
        umbral = sbu(sorted(int(k) for k in ecuador()["sbu_por_anio"])[-1])
    bajo = sum(1 for sal, tc in emp if sal is not None and sal < (umbral if tc == "Tiempo completo" else umbral / 2))
    bq = conn.execute(f"SELECT COUNT(*) FROM quejas_reclamos WHERE id_sucursal IN ({ph}) AND estado IN ('Recibido','En proceso')", par).fetchone()[0]
    be = conn.execute(f"SELECT COUNT(*) FROM eventos_mantenimiento WHERE id_sucursal IN ({ph}) AND estado<>'Resuelto'", par).fetchone()[0]
    return dict(cartera=cart, vencida=vencida, b0=b0, b1=b1, b2=b2, b3=b3, emitidas=nfac,
                eq_total=len(eq), eq_venc=ev, eq_prox=evp, eq_valor=round(vhist, 2), eq_dep=round(vdep, 2),
                eq_libros=round(vlib, 2), emp_act=len(emp),
                nomina=sum(e[0] or 0 for e in emp), bajo_sbu=bajo, backlog_q=bq, backlog_ev=be)


def cobertura(mes: str, scope: list[int], conn: sqlite3.Connection) -> tuple[int, int]:
    """Dias con asistencia en (mes, sucursal) frente a habiles. Devuelve (cubiertos, habiles)."""
    hab = dias_habiles(mes)
    out_c = out_h = 0
    for s in scope:
        n = conn.execute("SELECT COUNT(DISTINCT substr(fecha,1,10)) FROM asistencia_personal WHERE substr(fecha,1,7)=? AND id_sucursal=?", [mes, s]).fetchone()[0]
        out_c += n
        out_h += hab
    return out_c, out_h


DEFINICIONES: list[dict] = [
    {"id": "ingresos_subtotal", "cat": [1, 2, 3, 4], "es": "Ingresos totales (subtotal sin IVA)", "en": "Total revenue (subtotal w/o VAT)", "formula": "SUM(subtotal) por fecha_emision", "fuente": "facturacion_clientes", "unidad": "USD"},
    {"id": "iva_recaudado", "cat": [5], "es": "IVA recaudado", "en": "VAT collected", "formula": "SUM(iva)", "fuente": "facturacion_clientes", "unidad": "USD"},
    {"id": "facturas_emitidas", "cat": [], "es": "Facturas emitidas", "en": "Invoices issued", "formula": "COUNT por fecha_emision", "fuente": "facturacion_clientes", "unidad": "facturas"},
    {"id": "facturas_pagadas", "cat": [], "es": "Facturas pagadas (emitidas en el periodo)", "en": "Paid invoices", "formula": "COUNT estado Pagada por fecha_emision", "fuente": "facturacion_clientes", "unidad": "facturas"},
    {"id": "facturas_vencidas", "cat": [], "es": "Facturas vencidas (emitidas en el periodo)", "en": "Overdue invoices", "formula": "COUNT estado Vencida por fecha_emision", "fuente": "facturacion_clientes", "unidad": "facturas"},
    {"id": "tardanzas", "cat": [], "es": "Tardanzas (jornadas con estado Tardanza)", "en": "Late arrivals", "formula": "COUNT estado Tardanza por fecha", "fuente": "asistencia_personal", "unidad": "jornadas"},
    {"id": "costo_historico", "cat": [93], "es": "Valor inventario a costo histórico", "en": "Inventory at historical cost", "formula": "SUM(costo_compra) al cierre", "fuente": "inventario_equipos", "unidad": "USD"},
    {"id": "depreciacion_mensual", "cat": [94], "es": "Depreciación mensual (lineal)", "en": "Monthly depreciation", "formula": "SUM(costo_compra / vida_util_meses)", "fuente": "inventario_equipos", "unidad": "USD"},
    {"id": "valor_libros", "cat": [96], "es": "Valor en libros (lineal, sin bajar de cero)", "en": "Book value", "formula": "SUM(MAX(costo - edad_meses x dep_mensual, 0))", "fuente": "inventario_equipos", "unidad": "USD"},
    {"id": "servicios_prestados", "cat": [26], "es": "Unidades de servicio prestadas", "en": "Service units delivered", "formula": "SUM(cantidad)", "fuente": "facturacion_clientes", "unidad": "unidades"},
    {"id": "gastos_servicios_basicos", "cat": [79], "es": "Gasto en servicios basicos", "en": "Utilities expense", "formula": "SUM(monto_total) por periodo", "fuente": "servicios_basicos", "unidad": "USD"},
    {"id": "gastos_mantenimiento", "cat": [60], "es": "Gasto en mantenimiento", "en": "Maintenance expense", "formula": "SUM(costo_total) por fecha_inicio", "fuente": "eventos_mantenimiento", "unidad": "USD"},
    {"id": "gastos_insumos", "cat": [107], "es": "Gasto en insumos", "en": "Supplies expense", "formula": "SUM(monto_total) por fecha_compra", "fuente": "compras_insumos", "unidad": "USD"},
    {"id": "gastos_nomina", "cat": [], "es": "Nomina estimada (salario_base de activos por mes)", "en": "Estimated payroll (active base salary per month)", "formula": "SUM(salario_base) de empleados activos. Es una estimacion: no hay tabla de nomina.", "fuente": "empleados", "unidad": "USD"},
    {"id": "compensaciones_clientes", "cat": [52], "es": "Compensaciones pagadas a clientes", "en": "Customer compensations", "formula": "SUM(costo_compensacion) por fecha_reclamo. Manual de Atencion al Cliente: < 2% de los ingresos.", "fuente": "quejas_reclamos", "unidad": "USD"},
    {"id": "gastos_totales", "cat": [], "es": "Gastos totales (basicos + mantenimiento + insumos + nomina + compensaciones)", "en": "Total expenses", "formula": "Suma de los 5 rubros", "fuente": "5 tablas", "unidad": "USD"},
    {"id": "utilidad_operativa", "cat": [], "es": "Utilidad operativa", "en": "Operating profit", "formula": "Ingresos - gastos_totales", "fuente": "5 tablas + facturacion", "unidad": "USD"},
    {"id": "margen_operativo_pct", "cat": [], "es": "Margen operativo %", "en": "Operating margin %", "formula": "Utilidad / ingresos x 100", "fuente": "calculado", "unidad": "%"},
    {"id": "horas_parado", "cat": [65, 66], "es": "Horas parado por mantenimiento", "en": "Downtime hours", "formula": "SUM(horas_parado). Manual de Mantenimiento: < 10 por sucursal al ano.", "fuente": "eventos_mantenimiento", "unidad": "h"},
    {"id": "disponibilidad_pct", "cat": [67], "es": "Disponibilidad operativa %", "en": "Operational availability %", "formula": "(Horas habiles - parado) / habiles x 100. Habiles = dias Lun-Vie x 8 h x sucursales activas.", "fuente": "eventos + sucursales", "unidad": "%"},
    {"id": "eventos_mantenimiento", "cat": [59], "es": "Eventos de mantenimiento", "en": "Maintenance events", "formula": "COUNT por fecha_inicio", "fuente": "eventos_mantenimiento", "unidad": "eventos"},
    {"id": "reclamos_recibidos", "cat": [42], "es": "Reclamos recibidos", "en": "Complaints received", "formula": "COUNT por fecha_reclamo", "fuente": "quejas_reclamos", "unidad": "reclamos"},
    {"id": "satisfaccion_promedio", "cat": [41], "es": "Satisfaccion promedio (ignora 0 = sin calificar)", "en": "Average satisfaction (ignores 0 = unrated)", "formula": "AVG(satisfaccion_cliente) WHERE <> 0", "fuente": "quejas_reclamos", "unidad": "1-5"},
    {"id": "empleados_activos", "cat": [], "es": "Empleados activos", "en": "Active employees", "formula": "COUNT estado Activo con ingreso <= fin de mes", "fuente": "empleados", "unidad": "personas"},
    {"id": "horas_trabajadas", "cat": [], "es": "Horas trabajadas", "en": "Hours worked", "formula": "SUM(horas_trabajadas)", "fuente": "asistencia_personal", "unidad": "h"},
    {"id": "horas_extra", "cat": [], "es": "Horas extra", "en": "Overtime hours", "formula": "SUM(horas_extra). Manual de RR.HH.: < 5% de la nomina; max 4/dia y 12/semana.", "fuente": "asistencia_personal", "unidad": "h"},
    {"id": "ausentismo_pct", "cat": [], "es": "Ausentismo % (horas_ausencia / programadas). Muestra Datos insuficientes si el mes cubre < 50% de dias habiles.", "en": "Absenteeism %. Shows Insufficient data if month covers < 50% of business days.", "formula": "SUM(ausencia)/SUM(programadas) x 100. Manual de RR.HH.: < 3%.", "fuente": "asistencia_personal", "unidad": "%"},
    {"id": "puntualidad_pct", "cat": [], "es": "Puntualidad % (presentes sin tardanza / presentes + tardanzas)", "en": "Punctuality %", "formula": "Presente con <=5 min / (Presente + Tardanza) x 100. Manual de RR.HH.: > 95%.", "fuente": "asistencia_personal", "unidad": "%"},
    {"id": "ingreso_por_empleado", "cat": [10], "es": "Ingreso por empleado", "en": "Revenue per employee", "formula": "Ingresos / empleados_activos", "fuente": "facturacion + empleados", "unidad": "USD"},
    {"id": "costo_por_servicio", "cat": [24], "es": "Costo por servicio prestado", "en": "Cost per service", "formula": "Gastos_totales / SUM(cantidad)", "fuente": "5 tablas", "unidad": "USD"},
    {"id": "cuentas_por_cobrar_total", "cat": [11], "es": "Cartera por cobrar al cierre (emitida y no pagada: Pendiente + Vencida por fechas)", "en": "Accounts receivable at close (issued and unpaid)", "formula": "SUM(total) WHERE emision<=cierre AND (pago IS NULL OR pago>cierre)", "fuente": "facturacion_clientes", "unidad": "USD"},
    {"id": "dias_cobro_promedio", "cat": [14], "es": "Dias promedio de cobro (pagadas; no es DSO contable)", "en": "Average collection days", "formula": "AVG(dias_cobro)", "fuente": "facturacion_clientes", "unidad": "dias"},
    {"id": "tasa_morosidad_pct", "cat": [13], "es": "Mora: cartera vencida al cierre / facturado acumulado x 100 (misma regla de vencida que cartera)", "en": "Delinquency rate (same past-due rule as receivables)", "formula": "Vencida_al_cierre / SUM(total) x 100", "fuente": "facturacion_clientes", "unidad": "%"},
    {"id": "ticket_promedio", "cat": [6], "es": "Ticket promedio", "en": "Average ticket", "formula": "Ingresos / facturas", "fuente": "facturacion_clientes", "unidad": "USD"},
    {"id": "top_clientes_pct", "cat": [58], "es": "Concentracion top 5 clientes", "en": "Top-5 customer concentration", "formula": "Top5 subtotal / ingresos x 100", "fuente": "facturacion_clientes", "unidad": "%"},
    {"id": "top_proveedores_pct", "cat": [110], "es": "Concentracion top 3 proveedores", "en": "Top-3 supplier concentration", "formula": "Top3 monto / compras x 100", "fuente": "compras_insumos", "unidad": "%"},
    {"id": "mtbf_horas", "cat": [69], "es": "MTBF: horas habiles / fallas", "en": "MTBF", "formula": "Habiles del periodo / eventos", "fuente": "eventos + sucursales", "unidad": "h"},
    {"id": "mttr_horas", "cat": [68], "es": "MTTR: horas parado / eventos", "en": "MTTR", "formula": "SUM(parado) / eventos", "fuente": "eventos_mantenimiento", "unidad": "h"},
    {"id": "costo_mant_por_hora", "cat": [61], "es": "Costo de mantenimiento por hora parado", "en": "Maintenance cost per downtime hour", "formula": "Gasto_mant / horas_parado", "fuente": "eventos_mantenimiento", "unidad": "USD/h"},
    {"id": "equipos_vencidos", "cat": [97], "es": "Equipos fuera de vida util", "en": "Assets past useful life", "formula": "COUNT(edad_meses > vida_util_meses) al cierre", "fuente": "inventario_equipos", "unidad": "equipos"},
    {"id": "equipos_fuera_vida_pct", "cat": [97], "es": "% equipos fuera de vida util", "en": "% assets past useful life", "formula": "Vencidos / total x 100", "fuente": "inventario_equipos", "unidad": "%"},
    {"id": "mantenimientos_proximos_30d", "cat": [104], "es": "Mantenimientos en 30 dias", "en": "Maintenance due in 30 days", "formula": "COUNT(proximo_mantenimiento en (cierre, cierre+30])", "fuente": "inventario_equipos", "unidad": "equipos"},
    {"id": "tasa_resolucion_pct", "cat": [44], "es": "% reclamos resueltos", "en": "% complaints resolved", "formula": "Resueltos+Cerrados con dias / total x 100", "fuente": "quejas_reclamos", "unidad": "%"},
    {"id": "tiempo_medio_resolucion", "cat": [46], "es": "Tiempo medio de resolucion. Manual de Atencion al Cliente: < 2 dias.", "en": "Mean time to resolve", "formula": "AVG(dias_resolucion)", "fuente": "quejas_reclamos", "unidad": "dias"},
    {"id": "costo_hora_extra", "cat": [], "es": "Costo estimado de horas extra (salario/240 x recargo ecuador.json)", "en": "Estimated overtime cost", "formula": "SUM(horas_extra x salario_base/240 x 1.5)", "fuente": "asistencia + empleados", "unidad": "USD"},
    {"id": "backlog_reclamos", "cat": [45], "es": "Reclamos abiertos (Recibido/En proceso)", "en": "Open complaints", "formula": "COUNT al cierre", "fuente": "quejas_reclamos", "unidad": "reclamos"},
    {"id": "backlog_eventos", "cat": [75], "es": "Eventos sin resolver", "en": "Unresolved events", "formula": "COUNT estado <> Resuelto al cierre", "fuente": "eventos_mantenimiento", "unidad": "eventos"},
    {"id": "clientes_activos", "cat": [56], "es": "Clientes activos (RUC distintos)", "en": "Active customers", "formula": "COUNT(DISTINCT cliente_ruc)", "fuente": "facturacion_clientes", "unidad": "clientes"},
    {"id": "tasa_cobro_pct", "cat": [15], "es": "% facturas pagadas", "en": "% invoices paid", "formula": "Pagadas / total x 100", "fuente": "facturacion_clientes", "unidad": "%"},
    {"id": "ratio_nomina_ingresos_pct", "cat": [22], "es": "Nomina / ingresos %", "en": "Payroll to revenue %", "formula": "Nomina / ingresos x 100", "fuente": "empleados + facturacion", "unidad": "%"},
    {"id": "intensidad_energetica", "cat": [82], "es": "Intensidad energetica (kWh por empleado)", "en": "Energy intensity", "formula": "SUM(kWh) / empleados_activos", "fuente": "servicios_basicos + empleados", "unidad": "kWh/emp"},
    {"id": "cumplimiento_sla_pct", "cat": [47], "es": "% reclamos dentro del plazo del manual (Alta 1, Media 2, Baja 3 dias habiles)", "en": "% complaints within SLA (business days)", "formula": "Dentro de plazo / resueltos x 100", "fuente": "quejas + manual", "unidad": "%"},
    {"id": "empleados_bajo_sbu", "cat": [155], "es": "Empleados bajo el SBU del ano (medio tiempo: mitad)", "en": "Employees below minimum wage", "formula": "COUNT(salario < SBU) con SBU de ecuador.json", "fuente": "empleados + ecuador.json", "unidad": "personas"},
    {"id": "cumplimiento_salario_pct", "cat": [155], "es": "% empleados con salario >= SBU del ano (medio tiempo: >= SBU/2)", "en": "% employees at or above minimum wage", "formula": "Cumplen / activos x 100 con SBU de ecuador.json", "fuente": "empleados + ecuador.json", "unidad": "%"},    {"id": "iva_correcto_pct", "cat": [156], "es": "% facturas con IVA de iva.json segun fecha_emision", "en": "% invoices with correct VAT", "formula": "Correctas / total x 100", "fuente": "facturacion + iva.json", "unidad": "%"},
]
DEF_POR_ID = {d["id"]: d for d in DEFINICIONES}


def _agrega(nombre: str, base: dict[str, dict], foto_ref: dict, habiles: int, conn=None, scope=None, ref="") -> Any:
    tot = lambda k: sum(m[k] for m in base.values())
    ing, gsb, gmt, gin = tot("ing"), tot("sb"), tot("ev_costo"), tot("com_monto")
    comp = tot("comp")
    nom = foto_ref["nomina"] * max(1, len(base)) if base else 0.0
    gastos = gsb + gmt + gin + comp + nom
    # hay_datos: alguna fila en el periodo (cualquier tabla). Sin filas todo es
    # null, aunque la nomina o el calendario existan: no se inventan datos.
    hay_datos = any(tot(k) for k in ("nfac", "com_n", "ev_n", "q_n", "sb_n", "trab",
                                     "prog", "punt_base", "dias_n", "res_n"))
    if nombre == "ingresos_subtotal":
        return round(ing, 2) if tot("nfac") else None
    if nombre == "iva_recaudado":
        return round(tot("iva"), 2) if tot("nfac") else None
    if nombre == "facturas_emitidas":
        return tot("nfac") or None
    if nombre == "facturas_pagadas":
        return tot("npag_em") if tot("nfac") else None
    if nombre == "facturas_vencidas":
        return tot("nvenc") if tot("nfac") else None
    if nombre == "tardanzas":
        return tot("tard") if tot("punt_base") else None
    if nombre == "servicios_prestados":
        return tot("cant") if tot("nfac") else None
    if nombre == "gastos_servicios_basicos":
        return round(gsb, 2) if tot("sb_n") else None
    if nombre == "gastos_mantenimiento":
        return round(gmt, 2) if tot("ev_n") else None
    if nombre == "gastos_insumos":
        return round(gin, 2) if tot("com_n") else None
    if nombre == "gastos_nomina":
        return None if not hay_datos else round(nom, 2)
    if nombre == "compensaciones_clientes":
        return round(comp, 2) if tot("q_n") else None
    if nombre == "gastos_totales":
        return round(gastos, 2) if hay_datos else None
    if nombre == "utilidad_operativa":
        return round(ing - gastos, 2) if hay_datos else None
    if nombre == "margen_operativo_pct":
        return round(100 * (ing - gastos) / ing, 2) if ing else None
    if nombre == "horas_parado":
        return round(tot("ev_horas"), 2) if tot("ev_n") else None
    if nombre == "disponibilidad_pct":
        hab = habiles or 0
        return round(100 * (hab - tot("ev_horas")) / hab, 2) if hab and hay_datos else None
    if nombre == "eventos_mantenimiento":
        return tot("ev_n") or None
    if nombre == "reclamos_recibidos":
        return tot("q_n") or None
    if nombre == "satisfaccion_promedio":
        s, n = tot("sat_sum"), tot("sat_n")
        return round(s / n, 2) if n else None
    if nombre == "empleados_activos":
        return foto_ref["emp_act"] or None
    if nombre == "horas_trabajadas":
        return round(tot("trab"), 2) if tot("punt_base") else None
    if nombre == "horas_extra":
        return round(tot("extra"), 2) if tot("punt_base") else None
    if nombre == "ingreso_por_empleado":
        return round(ing / foto_ref["emp_act"], 2) if foto_ref["emp_act"] else None
    if nombre == "costo_por_servicio":
        return round(gastos / tot("cant"), 2) if tot("cant") else None
    if nombre == "cuentas_por_cobrar_total":
        return round(foto_ref["cartera"], 2) if foto_ref["emitidas"] else None
    if nombre == "dias_cobro_promedio":
        return round(tot("dias_sum") / tot("dias_n"), 2) if tot("dias_n") else None
    if nombre == "tasa_morosidad_pct":
        ph = ",".join("?" for _ in (scope or [0]))
        tot_fac = conn.execute(f"SELECT COALESCE(SUM(total),0) FROM facturacion_clientes WHERE id_sucursal IN ({ph})", scope or [0]).fetchone()[0] if conn is not None and scope else 0
        return round(100 * foto_ref["vencida"] / tot_fac, 2) if tot_fac else None
    if nombre == "ticket_promedio":
        return round(ing / tot("nfac"), 2) if tot("nfac") else None
    if nombre == "mtbf_horas":
        return round(habiles / tot("ev_n"), 1) if habiles and tot("ev_n") else None
    if nombre == "mttr_horas":
        return round(tot("ev_horas") / tot("ev_n"), 2) if tot("ev_n") else None
    if nombre == "costo_mant_por_hora":
        return round(gmt / tot("ev_horas"), 2) if gmt and tot("ev_horas") else None
    if nombre == "equipos_vencidos":
        return foto_ref["eq_venc"] if foto_ref["eq_total"] else None
    if nombre == "costo_historico":
        return foto_ref["eq_valor"] if foto_ref["eq_total"] else None
    if nombre == "depreciacion_mensual":
        return round(foto_ref["eq_dep"], 2) if foto_ref["eq_total"] else None
    if nombre == "valor_libros":
        return round(foto_ref["eq_libros"], 2) if foto_ref["eq_total"] else None
    if nombre == "equipos_fuera_vida_pct":
        t = foto_ref["eq_total"]
        return round(100 * foto_ref["eq_venc"] / t, 1) if t else None
    if nombre == "mantenimientos_proximos_30d":
        return foto_ref["eq_prox"] if foto_ref["eq_total"] else None
    if nombre == "tasa_resolucion_pct":
        return round(100 * tot("res_n") / tot("q_n"), 1) if tot("q_n") else None
    if nombre == "tiempo_medio_resolucion":
        return round(tot("dres_sum") / tot("dres_n"), 2) if tot("dres_n") else None
    if nombre == "backlog_reclamos":
        return foto_ref["backlog_q"] or None
    if nombre == "backlog_eventos":
        return foto_ref["backlog_ev"] or None
    if nombre == "tasa_cobro_pct":
        return round(100 * tot("npag") / tot("nfac"), 1) if tot("nfac") else None
    if nombre == "ratio_nomina_ingresos_pct":
        return round(100 * nom / ing, 1) if ing else None
    if nombre == "intensidad_energetica":
        return round(tot("kwh") / foto_ref["emp_act"], 1) if foto_ref["emp_act"] else None
    if nombre == "cumplimiento_sla_pct":
        return round(100 * tot("sla_ok") / tot("sla_n"), 1) if tot("sla_n") else None
    if nombre == "empleados_bajo_sbu":
        return foto_ref["bajo_sbu"] if foto_ref["emp_act"] else None
    if nombre == "cumplimiento_salario_pct":
        t = foto_ref["emp_act"]
        return round(100 * (t - foto_ref["bajo_sbu"]) / t, 1) if t else None
    if nombre == "iva_correcto_pct":
        return round(100 * tot("iva_ok") / tot("iva_n"), 1) if tot("iva_n") else None
    if nombre == "puntualidad_pct":
        return round(100 * tot("punt_ok") / tot("punt_base"), 1) if tot("punt_base") else None
    return None


def _extras(nombre: str, conn, base, foto_ref, scope, ref) -> Any:
    tot = lambda k: sum(m[k] for m in base.values())
    if nombre == "ausentismo_pct":
        prog = tot("prog")
        return round(100 * tot("aus") / prog, 2) if prog else None
    if nombre == "costo_hora_extra":
        per = {}
        div, fac = divisor_hora(), factor_extra()
        for emp, sal in conn.execute("SELECT id_empleado, salario_base FROM empleados"):
            per[emp] = (sal or 0) / div * fac
        total = 0.0
        for m in base:
            for emp, hx in conn.execute("SELECT id_empleado, SUM(horas_extra) FROM asistencia_personal WHERE substr(fecha,1,7)=? GROUP BY id_empleado", [m]):
                total += (hx or 0) * per.get(emp, 0)
        return round(total, 2) or None
    if nombre == "top_clientes_pct":
        ph = ",".join("?" for _ in scope)
        d0 = min(base) + "-01" if base else "2100-01-01"
        d1 = max(base) + "-31" if base else "2000-01-01"
        filas = conn.execute(f"SELECT cliente_nombre, SUM(subtotal) FROM facturacion_clientes WHERE fecha_emision BETWEEN ? AND ? AND id_sucursal IN ({ph}) GROUP BY cliente_nombre ORDER BY 2 DESC", [d0, d1] + scope).fetchall()
        total = sum(r[1] or 0 for r in filas)
        top5 = sum(r[1] or 0 for r in filas[:5])
        return round(100 * top5 / total, 1) if total else None
    if nombre == "top_proveedores_pct":
        ph = ",".join("?" for _ in scope)
        d0 = min(base) + "-01" if base else "2100-01-01"
        d1 = max(base) + "-31" if base else "2000-01-01"
        filas = conn.execute(f"SELECT proveedor, SUM(monto_total) FROM compras_insumos WHERE fecha_compra BETWEEN ? AND ? AND id_sucursal IN ({ph}) GROUP BY proveedor ORDER BY 2 DESC", [d0, d1] + scope).fetchall()
        total = sum(r[1] or 0 for r in filas)
        top3 = sum(r[1] or 0 for r in filas[:3])
        return round(100 * top3 / total, 1) if total else None
    if nombre == "clientes_activos":
        if not base or not scope:
            return None
        ph = ",".join("?" for _ in scope)
        d0, d1 = min(base) + "-01", max(base) + "-31"
        n = conn.execute(f"SELECT COUNT(DISTINCT cliente_ruc) FROM facturacion_clientes WHERE fecha_emision BETWEEN ? AND ? AND id_sucursal IN ({ph})", [d0, d1] + scope).fetchone()[0]
        return n or None
    return None


def estado(valor: Any, nombre: str) -> str:
    if valor is None:
        return "sin_datos"
    r = reglas().get(nombre, {})
    if r.get("mejor") in (None, "info"):
        return "info"
    if r["mejor"] == "bajo":
        if "verde_max" in r and valor <= r["verde_max"]:
            return "verde"
        if "amarillo_max" in r and valor <= r["amarillo_max"]:
            return "amarillo"
        return "rojo" if ("verde_max" in r or "amarillo_max" in r) else "info"
    if valor >= r.get("verde_min", float("inf")):
        return "verde"
    if valor >= r.get("amarillo_min", float("inf")):
        return "amarillo"
    return "rojo"


def kpi(conn: sqlite3.Connection, nombre: str, desde: str, hasta: str, sucursales: list[int] | None = None, hoy: str | None = None) -> dict:
    """Calcula un KPI. Devuelve value, unit, prev_value, delta_pct, trend, status y alertas."""
    if nombre not in DEF_POR_ID:
        raise KeyError(f"KPI desconocido: {nombre}")
    defin = DEF_POR_ID[nombre]
    ref = (hasta or "")[:10] or (hoy or date.today().isoformat())
    foto_ref = foto(conn, ref, sucursales or [])
    m_ok = medidas(conn, meses_entre(desde, hasta), sucursales or [])
    hab = sum(dias_habiles(m) * 8 * max(1, len([s for s in (sucursales or []) if s in sucursales_activas(conn)] or sucursales_activas(conn))) for m in m_ok) if m_ok else 0
    if nombre in ("ausentismo_pct", "costo_hora_extra", "top_clientes_pct", "top_proveedores_pct", "clientes_activos"):
        valor = _extras(nombre, conn, m_ok, foto_ref, sucursales or [], ref)
    else:
        valor = _agrega(nombre, m_ok, foto_ref, hab, conn, sucursales or [], ref)
    tendencia = []
    for m in m_ok:
        b1 = {m: m_ok[m]}
        f1 = foto(conn, m + "-28", sucursales or [])
        h1 = dias_habiles(m) * 8 * max(1, len(sucursales or [1]))
        if nombre in ("ausentismo_pct", "costo_hora_extra", "top_clientes_pct", "top_proveedores_pct", "clientes_activos"):
            v = _extras(nombre, conn, b1, f1, sucursales or [], m + "-28")
        else:
            v = _agrega(nombre, b1, f1, h1, conn, sucursales or [], m + "-28")
        item: dict[str, Any] = {"mes": m, "valor": v}
        if nombre == "ausentismo_pct":
            cub, tot_h = cobertura(m, sucursales or [], conn)
            item["insuficiente"] = not (tot_h and cub / tot_h >= 0.5)
        tendencia.append(item)
    ini = date.fromisoformat(desde[:10])
    n_meses = len(m_ok)
    previo = None
    if n_meses:
        fin_prev = date(ini.year, ini.month, 1) - timedelta(days=1)
        y, m = fin_prev.year, fin_prev.month - (n_meses - 1) % 12
        while m <= 0:
            m += 12
            y -= 1
        y -= (n_meses - 1) // 12
        mp = meses_entre(date(y, m, 1).isoformat(), fin_prev.isoformat())
        bp = medidas(conn, mp, sucursales or [])
        fp = foto(conn, fin_prev.isoformat(), sucursales or [])
        if nombre in ("ausentismo_pct", "costo_hora_extra", "top_clientes_pct", "top_proveedores_pct", "clientes_activos"):
            previo = _extras(nombre, conn, bp, fp, sucursales or [], fin_prev.isoformat())
        else:
            previo = _agrega(nombre, bp, fp, 0, conn, sucursales or [], fin_prev.isoformat())
    delta = round(100 * (valor - previo) / abs(previo), 2) if valor is not None and previo else None
    alertas = []
    nom_mes = foto_ref["nomina"]
    for mes, m in m_ok.items():
        g = m["sb"] + m["ev_costo"] + m["com_monto"] + m["comp"] + nom_mes
        if g > 0 and m["ing"] / g < 0.5:
            alertas.append({"mes": mes, "es": AVISO_ES, "en": AVISO_EN})
            break
    if nombre == "ausentismo_pct" and tendencia and all(t.get("insuficiente") for t in tendencia):
        alertas.append({"mes": None, "es": "Datos insuficientes", "en": "Insufficient data"})
    resp: dict[str, Any] = {"id": nombre, "value": valor, "unit": defin["unidad"], "prev_value": previo,
            "delta_pct": delta, "trend": tendencia, "status": estado(valor, nombre), "alertas": alertas}
    if nombre == "cuentas_por_cobrar_total":
        resp["detalle"] = {"b0_30": round(foto_ref["b0"], 2), "b31_60": round(foto_ref["b1"], 2),
                           "b61_90": round(foto_ref["b2"], 2), "b90": round(foto_ref["b3"], 2)}
    return resp


def desglose(conn: sqlite3.Connection, nombre: str, por: str, desde: str, hasta: str, sucursales: list[int]) -> list[dict]:
    """Desglose mensual por sucursal, servicio, categoria, tipo, canal o proveedor."""
    mapa = {
        "ingresos_subtotal": ("facturacion_clientes", "fecha_emision", "SUM(subtotal)"),
        "facturas_emitidas": ("facturacion_clientes", "fecha_emision", "COUNT(*)"),
        "gastos_mantenimiento": ("eventos_mantenimiento", "fecha_inicio", "SUM(costo_total)"),
        "eventos_mantenimiento": ("eventos_mantenimiento", "fecha_inicio", "COUNT(*)"),
        "horas_parado": ("eventos_mantenimiento", "fecha_inicio", "SUM(horas_parado)"),
        "reclamos_recibidos": ("quejas_reclamos", "fecha_reclamo", "COUNT(*)"),
        "compensaciones_clientes": ("quejas_reclamos", "fecha_reclamo", "SUM(costo_compensacion)"),
        "gastos_insumos": ("compras_insumos", "fecha_compra", "SUM(monto_total)"),
        "gastos_servicios_basicos": ("servicios_basicos", "periodo", "SUM(monto_total)"),
    }
    if nombre not in mapa:
        raise KeyError(f"sin desglose para {nombre}")
    tabla, fcol, agg = mapa[nombre]
    grupo = {"sucursal": "id_sucursal", "servicio": "id_servicio", "categoria": "categoria",
             "tipo": "tipo_evento", "canal": "canal_recepcion", "proveedor": "proveedor", "cliente": "cliente_nombre",
             "gravedad": "gravedad"}.get(por)
    if not grupo:
        raise KeyError(f"desglose desconocido: {por}")
    from app.contracts import load_contracts as _lc
    tcols = {c["name"] for c in _lc()[tabla]["columns"]}
    if por == "categoria" and tabla == "facturacion_clientes":
        q = (f'SELECT substr(f."{fcol}",1,7) AS m, s.categoria, {agg} FROM "{tabla}" f JOIN servicios s ON s.id_servicio=f.id_servicio '
             f'WHERE f."{fcol}" BETWEEN ? AND ? AND f.id_sucursal IN ({",".join("?" for _ in sucursales)}) GROUP BY m, s.categoria')
    elif por == "tipo" and tabla == "quejas_reclamos":
        q = (f'SELECT substr("{fcol}",1,7) AS m, tipo_reclamo, {agg} FROM "{tabla}" WHERE "{fcol}" BETWEEN ? AND ? '
             f'AND id_sucursal IN ({",".join("?" for _ in sucursales)}) GROUP BY m, tipo_reclamo')
    elif por == "tipo" and tabla == "eventos_mantenimiento":
        q = (f'SELECT substr("{fcol}",1,7) AS m, tipo_evento, {agg} FROM "{tabla}" WHERE "{fcol}" BETWEEN ? AND ? '
             f'AND id_sucursal IN ({",".join("?" for _ in sucursales)}) GROUP BY m, tipo_evento')
    elif por == "cliente" and tabla == "facturacion_clientes":
        q = (f'SELECT substr("{fcol}",1,7) AS m, cliente_nombre, {agg} FROM "{tabla}" WHERE "{fcol}" BETWEEN ? AND ? '
             f'AND id_sucursal IN ({",".join("?" for _ in sucursales)}) GROUP BY m, cliente_nombre ORDER BY {agg} DESC LIMIT 100')
    else:
        if grupo not in tcols:
            raise KeyError(f"{tabla} no tiene {por}")
        q = (f'SELECT substr("{fcol}",1,7) AS m, "{grupo}", {agg} FROM "{tabla}" WHERE "{fcol}" BETWEEN ? AND ? '
             f'AND id_sucursal IN ({",".join("?" for _ in sucursales)}) GROUP BY m, "{grupo}"')
    d0, d1 = desde[:10], hasta[:10]
    if tabla == "servicios_basicos":
        d0, d1 = desde[:7], hasta[:7]
    return [{"mes": r[0], "grupo": r[1], "valor": r[2]} for r in conn.execute(q, [d0, d1] + sucursales)]
