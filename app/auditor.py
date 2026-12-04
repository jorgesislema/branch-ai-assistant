"""Auditor automatico: reglas fijas en SQL, cada hallazgo con regla, filas y gravedad."""
import csv
import json
import random
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

REGLAS_PATH = Path(__file__).with_name("rules") / "manual_rules.json"
ECUADOR_PATH = Path(__file__).with_name("rules") / "ecuador.json"


@lru_cache(maxsize=1)
def manual() -> dict:
    return json.loads(REGLAS_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def feriados() -> set[str]:
    return set(json.loads(ECUADOR_PATH.read_text(encoding="utf-8")).get("feriados_nacionales", {}).get("dias", []))


def habiles_entre(a: date, b: date) -> int:
    """Dias habiles entre a (excluido) y b (incluido). Sin sabados, domingos ni feriados."""
    fer = feriados()
    n = 0
    d = a + timedelta(days=1)
    while d <= b:
        if d.weekday() < 5 and d.isoformat() not in fer:
            n += 1
        d += timedelta(days=1)
    return n


def _h(tabla: str, clave: str, regla: str, manual_txt: str, gravedad: str, resumen: str, filas: list) -> dict:
    return {"clave": f"{tabla}:{clave}" if clave else tabla, "regla": regla, "manual": manual_txt,
            "gravedad": gravedad, "resumen": resumen, "filas": filas[:50], "n": len(filas)}


def evaluar(conn, ref: str | None = None, quar_dir: Path | None = None) -> list[dict]:
    """Corre todas las reglas SQL fijas. ref = fecha de cierre YYYY-MM-DD (hoy por defecto)."""
    ref = (ref or date.today().isoformat())[:10]
    out: list[dict] = []
    man = manual()

    dup = conn.execute("SELECT numero_factura, GROUP_CONCAT(id_factura) AS ids, COUNT(*) AS n FROM facturacion_clientes GROUP BY numero_factura HAVING n>1").fetchall()
    if dup:
        out.append(_h("facturacion", "numero_duplicado", "Facturas con número repetido", "Control interno",
                      "alta", f"{len(dup)} números de factura repetidos",
                      [{"numero": r[0], "facturas": r[1]} for r in dup]))
    mal = conn.execute("SELECT id_factura, subtotal, iva, total FROM facturacion_clientes WHERE ABS(total-(subtotal+iva))>0.011").fetchall()
    if mal:
        out.append(_h("facturacion", "total_no_cuadra", "Facturas con total que no cuadra (subtotal + IVA)", "Control interno",
                      "media", f"{len(mal)} facturas con total distinto de subtotal + IVA",
                      [{"id": r[0], "subtotal": r[1], "iva": r[2], "total": r[3]} for r in mal]))
    pre = conn.execute("SELECT id_factura, fecha_emision, fecha_pago FROM facturacion_clientes WHERE fecha_pago IS NOT NULL AND fecha_pago<fecha_emision").fetchall()
    if pre:
        out.append(_h("facturacion", "pago_antes_emision", "Pagos con fecha anterior a la emisión", "Control interno",
                      "alta", f"{len(pre)} pagos antes de la emisión",
                      [{"id": r[0], "emision": r[1], "pago": r[2]} for r in pre]))
    red = conn.execute("SELECT proveedor, monto_total, GROUP_CONCAT(id_compra) AS ids, COUNT(*) AS n FROM compras_insumos WHERE monto_total>=100 AND CAST(monto_total AS INTEGER)=monto_total AND monto_total%100=0 GROUP BY proveedor, monto_total HAVING n>=2").fetchall()
    if red:
        out.append(_h("compras", "monto_redondo_repetido", "Montos redondos repetidos del mismo proveedor", "Control interno",
                      "media", f"{len(red)} montos redondos repetidos",
                      [{"proveedor": r[0], "monto": r[1], "compras": r[2], "veces": r[3]} for r in red]))
    sinf = conn.execute("SELECT id_compra, proveedor, fecha_compra FROM compras_insumos WHERE factura_numero IS NULL OR factura_numero=''").fetchall()
    if sinf:
        out.append(_h("compras", "sin_factura", "Compras sin número de factura", "Control interno",
                      "alta", f"{len(sinf)} compras sin factura",
                      [{"id": r[0], "proveedor": r[1], "fecha": r[2]} for r in sinf]))
    for prov, n, media, desv in conn.execute("SELECT proveedor, COUNT(*), AVG(monto_total), 0 FROM compras_insumos GROUP BY proveedor HAVING COUNT(*)>=4"):
        filas = conn.execute("SELECT id_compra, monto_total FROM compras_insumos WHERE proveedor=?", [prov]).fetchall()
        vals = [float(r[1]) for r in filas if r[1] is not None]
        m = sum(vals) / len(vals)
        var = sum((v - m) ** 2 for v in vals) / len(vals)
        de = var ** 0.5
        raras = [r for r in filas if de and abs(float(r[1]) - m) > 3 * de]
        if raras:
            out.append(_h("compras", f"fuera_rango:{prov}", f"Compras fuera de rango (> 3 desviaciones de {prov})", "Control interno",
                          "media", f"{len(raras)} compras fuera de rango en {prov}",
                          [{"id": r[0], "monto": r[1]} for r in raras]))
    sincont = conn.execute("SELECT a.id_asistencia, a.id_empleado, a.fecha, e.fecha_ingreso FROM asistencia_personal a JOIN empleados e ON e.id_empleado=a.id_empleado WHERE a.fecha<e.fecha_ingreso").fetchall()
    if sincont:
        out.append(_h("asistencia", "sin_contrato", "Asistencia antes del contrato (sin contrato activo)", "Control interno",
                      "alta", f"{len(sincont)} asistencias antes del ingreso",
                      [{"id": r[0], "empleado": r[1], "fecha": r[2]} for r in sincont]))
    he = conn.execute("SELECT id_asistencia, id_empleado, fecha, horas_extra FROM asistencia_personal WHERE horas_extra>?", [man["horas_extra_max"]["por_dia"]]).fetchall()
    if he:
        out.append(_h("asistencia", "extra_dia", f'Horas extra por encima del máximo diario ({man["horas_extra_max"]["por_dia"]} h)', man["horas_extra_max"].get("manual", "Manual de RR.HH."), "media",
                      f"{len(he)} jornadas exceden el máximo diario",
                      [{"id": r[0], "empleado": r[1], "fecha": r[2], "extra": r[3]} for r in he]))
    sem: dict[tuple, float] = {}
    for emp, f, hx in conn.execute("SELECT id_empleado, fecha, horas_extra FROM asistencia_personal WHERE horas_extra>0"):
        try:
            d = date.fromisoformat(f[:10])
            sem[(emp, d.isocalendar()[0], d.isocalendar()[1])] = sem.get((emp, d.isocalendar()[0], d.isocalendar()[1]), 0) + (hx or 0)
        except (ValueError, TypeError):
            pass
    exs = [{"empleado": e, "semana": f"{a}-S{s:02d}", "extra": round(h, 2)} for (e, a, s), h in sem.items() if h > man["horas_extra_max"]["por_semana"]]
    if exs:
        out.append(_h("asistencia", "extra_semana", f'Horas extra por encima del máximo semanal ({man["horas_extra_max"]["por_semana"]} h)', man["horas_extra_max"].get("manual", "Manual de RR.HH."), "media",
                      f"{len(exs)} semanas exceden el máximo", exs[:50]))
    tol = man["tardanza_min"]["tolerancia"]
    tar = conn.execute("SELECT id_asistencia, id_empleado, fecha, minutos_tardanza FROM asistencia_personal WHERE minutos_tardanza>?", [tol]).fetchall()
    if tar:
        out.append(_h("asistencia", "tardanza", f"Tardanzas mayores a la tolerancia ({tol} min)", man["tardanza_min"].get("manual", "Manual de RR.HH."), "baja",
                      f"{len(tar)} tardanzas sobre la tolerancia",
                      [{"id": r[0], "empleado": r[1], "fecha": r[2], "min": r[3]} for r in tar]))
    cs = conn.execute("SELECT id_reclamo, estado, fecha_resolucion, solucion_aplicada FROM quejas_reclamos WHERE estado IN ('Resuelto','Cerrado') AND (fecha_resolucion IS NULL OR fecha_resolucion='' OR solucion_aplicada IS NULL OR solucion_aplicada='')").fetchall()
    if cs:
        out.append(_h("reclamos", "sin_solucion", "Reclamos cerrados o resueltos sin solución registrada", "Control interno",
                      "media", f"{len(cs)} reclamos sin solución",
                      [{"id": r[0], "estado": r[1]} for r in cs]))
    sfin = conn.execute("SELECT id_evento FROM eventos_mantenimiento WHERE fecha_fin IS NULL OR fecha_fin=''").fetchall()
    if sfin:
        out.append(_h("mantenimiento", "sin_fin", "Eventos sin fecha de fin", "Control interno",
                      "alta", f"{len(sfin)} eventos sin fecha de fin", [{"id": r[0]} for r in sfin]))
    lim = (date.fromisoformat(ref) - timedelta(days=90)).isoformat()
    ina = conn.execute("SELECT username, role, last_login FROM users WHERE active=1 AND (last_login IS NULL OR last_login<?)", [lim]).fetchall()
    if ina:
        out.append(_h("sistema", "usuarios_inactivos", "Usuarios sin ingreso en 90 días", "Control interno",
                      "media", f"{len(ina)} usuarios inactivos",
                      [{"usuario": r[0], "rol": r[1], "ultimo": r[2]} for r in ina]))
    try:
        fuera = conn.execute("SELECT ts, username, action FROM audit_log WHERE action IN ('subida','deshace_carga','cambio_usuario','cambio_clave','borrado_retencion')").fetchall()
        mal_h = []
        for ts, u, a in fuera:
            try:
                d = date.fromisoformat((ts or "")[:10])
                h = int((ts or "")[11:13])
            except (ValueError, TypeError):
                continue
            if d.weekday() >= 5 or h < 7 or h >= 19:
                mal_h.append({"fecha": ts, "usuario": u, "accion": a})
        if mal_h:
            out.append(_h("sistema", "fuera_horario", "Cambios de datos fuera de horario laboral", "Control interno",
                          "baja", f"{len(mal_h)} cambios fuera de horario",
                          mal_h))
    except Exception:
        pass
    try:
        rep = conn.execute("SELECT id, username, ts, table_name FROM upload_log WHERE mode='replace' AND status='ok'").fetchall()
        if rep:
            out.append(_h("sistema", "reemplazo_total", "Cargas con reemplazo total (borra y carga)", "Control interno",
                          "media", f"{len(rep)} cargas con reemplazo",
                          [{"id": r[0], "usuario": r[1], "fecha": r[2], "tabla": r[3]} for r in rep]))
    except Exception:
        pass
    aut = man["proveedores_autorizados"]["por_tipo"]
    todos_aut = [p for v in aut.values() for p in v]
    noaut = conn.execute(f'SELECT id_evento, tipo_evento, proveedor, costo_total FROM eventos_mantenimiento WHERE proveedor NOT IN ({",".join("?" for _ in todos_aut)})', todos_aut).fetchall()
    if noaut:
        agudas = [r for r in noaut if r[1] in aut and r[2] not in aut.get(r[1], [])]
        hueco = [r for r in noaut if r[1] in man["proveedores_autorizados"]["sin_lista"]]
        monto = round(sum(float(r[3] or 0) for r in noaut), 2)
        out.append(_h("mantenimiento", "proveedor_no_autorizado",
                      f"Proveedor fuera de la lista de autorizados ({man['proveedores_autorizados']['manual']})",
                      man["proveedores_autorizados"]["manual"], "alta",
                      f"{len(noaut)} eventos por ${monto:,.2f}: {len(agudas)} incumplen su lista y {len(hueco)} son de tipos sin lista (el manual no los cubre)",
                      [{"evento": r[0], "tipo": r[1], "proveedor": r[2], "costo": r[3]} for r in noaut]))
    plazos = man["plazo_reclamos_habiles"]["dias"]
    det = []
    for grav, plz in plazos.items():
        filas = conn.execute("SELECT id_reclamo, fecha_reclamo, fecha_resolucion FROM quejas_reclamos WHERE gravedad=? AND estado IN ('Resuelto','Cerrado') AND fecha_resolucion IS NOT NULL", [grav]).fetchall()
        for r in filas:
            try:
                a, b = date.fromisoformat(r[1][:10]), date.fromisoformat(r[2][:10])
            except (ValueError, TypeError):
                continue
            if habiles_entre(a, b) > plz:
                det.append({"reclamo": r[0], "gravedad": grav, "habiles": habiles_entre(a, b), "plazo": plz})
    if det:
        out.append(_h("reclamos", "plazo_resolucion",
                      f"Reclamos resueltos fuera del plazo ({man['plazo_reclamos_habiles']['manual']})",
                      man["plazo_reclamos_habiles"]["manual"], "alta",
                      f"{len(det)} reclamos fuera de plazo en días hábiles", det))
    mx = man["compensacion_maxima"]["max_usd"]
    cm = conn.execute("SELECT id_reclamo, costo_compensacion FROM quejas_reclamos WHERE costo_compensacion IS NOT NULL AND costo_compensacion>?", [mx]).fetchall()
    if cm:
        out.append(_h("reclamos", "compensacion_maxima",
                      f"Compensación por encima del máximo autorizado (${mx}) ({man['compensacion_maxima']['manual']})",
                      man["compensacion_maxima"]["manual"], "alta",
                      f"{len(cm)} compensaciones sobre el máximo",
                      [{"reclamo": r[0], "monto": r[1]} for r in cm]))
    lim_p = man["compras_partidas_limite"]
    g: dict[tuple, list] = {}
    for r in conn.execute("SELECT id_compra, proveedor, fecha_compra, monto_total FROM compras_insumos"):
        g.setdefault((r[1], r[2]), []).append(r)
    partidas = [{"proveedor": k[0], "fecha": k[1], "compras": [x[0] for x in v], "total": round(sum(float(x[3] or 0) for x in v), 2)}
                for k, v in g.items() if len(v) > 1 and sum(float(x[3] or 0) for x in v) > lim_p]
    if partidas:
        out.append(_h("compras", "compras_partidas", f"Compras partidas (mismo proveedor y día superan ${lim_p})", "Control interno",
                      "alta", f"{len(partidas)} posibles compras partidas", partidas))
    try:
        suben = {r[0] for r in conn.execute("SELECT DISTINCT username FROM upload_log WHERE status='ok'")}
        aprueban = {r[0] for r in conn.execute("SELECT DISTINCT approved_by FROM report_log WHERE status IN ('aprobado','enviado') AND approved_by IS NOT NULL")}
        ambos = sorted(suben & aprueban)
        if ambos:
            out.append(_h("sistema", "segregacion", "Segregación de funciones: sube cargas y aprueba informes la misma persona", "Control interno",
                          "media", f"{len(ambos)} usuarios suben y aprueban", [{"usuario": u} for u in ambos]))
    except Exception:
        pass
    try:
        from app.kpis import foto as _foto
        scope = [r[0] for r in conn.execute("SELECT id_sucursal FROM sucursales")]
        cart = _foto(conn, ref, scope)["cartera"]
        if cart > man["cartera_vencida_alerta"]:
            out.append(_h("cartera", "vencida_alta", f"Cartera vencida sobre ${man['cartera_vencida_alerta']:,.0f}", "Control interno",
                          "alta", f"Cartera vencida ${cart:,.2f} al {ref}", [{"monto": round(cart, 2), "corte": ref}]))
    except Exception:
        pass
    anio = date.fromisoformat(ref).year
    try:
        from app.kpis import sbu as _sbu
        umbral = _sbu(anio)
    except KeyError:
        umbral = 0
    bajos = conn.execute("SELECT id_empleado, nombre_completo, cargo, tipo_contrato, salario_base FROM empleados WHERE estado='Activo' AND tipo_contrato='Tiempo completo' AND salario_base<?", [umbral]).fetchall()
    if bajos:
        out.append(_h("personal", "salario_bajo_sbu", f"Salario por debajo del SBU {anio} (${umbral:,.0f}) (Manual de RR.HH.)",
                      "Manual de RR.HH.", "alta", f"{len(bajos)} empleados de tiempo completo bajo el SBU",
                      [{"empleado": r[0], "cargo": r[2], "salario": r[4]} for r in bajos]))
    dob = conn.execute("SELECT cliente_nombre, GROUP_CONCAT(DISTINCT cliente_ruc) AS rucs, COUNT(DISTINCT cliente_ruc) AS n FROM facturacion_clientes GROUP BY cliente_nombre HAVING n>1").fetchall()
    if dob:
        out.append(_h("clientes", "doble_ruc", "Mismo cliente con dos RUC (falta tabla maestra de clientes)", "Control interno",
                      "media", f"{len(dob)} clientes con RUC distinto",
                      [{"cliente": r[0], "rucs": r[1]} for r in dob]))
    import difflib
    for tabla, col, umbral in (("compras_insumos", "categoria", 0.75), ("compras_insumos", "proveedor", 0.85)):
        vals = sorted({r[0] for r in conn.execute(f"SELECT DISTINCT {col} FROM {tabla}") if r[0]})
        pares = [f"'{a}' ~ '{b}'" for i, a in enumerate(vals) for b in vals[i + 1:]
                 if difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= umbral]
        if pares:
            out.append(_h("calidad", f"parecido_{col}", f"{col}: valores casi iguales (posible error de escritura)", "Control interno",
                          "baja", f"{len(pares)} pares parecidos en {col}", [{"par": p} for p in pares]))
    cero = conn.execute("SELECT id_reclamo, estado FROM quejas_reclamos WHERE satisfaccion_cliente=0 AND estado IN ('En proceso','Recibido')").fetchall()
    if cero:
        out.append(_h("reclamos", "satisfaccion_cero", "Satisfacción 0 en reclamos abiertos (significa 'sin calificar')", "Control interno",
                      "baja", f"{len(cero)} reclamos con 0 sin calificar",
                      [{"reclamo": r[0], "estado": r[1]} for r in cero]))
    qdir = quar_dir or (Path(__file__).resolve().parent.parent / "data" / "quarantine")
    if qdir.exists():
        rej = []
        for f in sorted(qdir.glob("*.csv")):
            try:
                with open(f, encoding="utf-8", newline="") as fh:
                    n = sum(1 for _ in __import__("csv").reader(fh)) - 1
                if n > 0:
                    rej.append({"tabla": f.stem, "filas": n})
            except Exception:
                pass
        if rej:
            out.append(_h("carga", "cuarentena", "Filas rechazadas en cuarentena (error real, ej. id duplicado)", "Control interno",
                          "media", f"{sum(r['filas'] for r in rej)} filas en cuarentena", rej))
    return out


def muestra(conn, tabla: str, n: int = 10, semilla: int = 1, modo: str = "aleatoria") -> dict:
    """Saca una muestra repetible: aleatoria (con semilla) o por monto (top-N)."""
    from app.contracts import load_contracts
    contratos = load_contracts()
    if tabla not in contratos:
        raise KeyError(tabla)
    pk = contratos[tabla]["primary_key"]
    filas = conn.execute(f'SELECT * FROM "{tabla}"').fetchall()
    cols = [c["name"] for c in contratos[tabla]["columns"]]
    monto_col = next((c for c in ("total", "monto_total", "costo_total", "subtotal", "costo_compensacion") if c in cols), None)
    if modo == "monto" and monto_col:
        filas = sorted(filas, key=lambda r: float(r[monto_col] or 0), reverse=True)[:n]
    else:
        rnd = random.Random(int(semilla))
        idx = sorted(rnd.sample(range(len(filas)), min(n, len(filas)))) if filas else []
        filas = [filas[i] for i in idx]
    return {"tabla": tabla, "modo": modo, "semilla": semilla, "n": len(filas),
            "filas": [{c: r[c] for c in cols} for r in filas]}
