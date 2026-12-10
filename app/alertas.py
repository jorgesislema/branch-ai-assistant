"""Alertas y planificador interno: evalua reglas tras cada carga y cada minuto.

Cada regla dispara solo en transicion (el mes anterior no cumplia), asi no
repite avisos de condiciones persistentes.
"""
import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import settings

log = logging.getLogger(__name__)

REGLAS_PATH = Path(__file__).with_name("kpi_rules.json")


def reglas() -> dict:
    return json.loads(REGLAS_PATH.read_text(encoding="utf-8")).get("alertas", {})


def meses_hasta(ref: str, n: int = 1) -> list[str]:
    y, m = int(ref[:4]), int(ref[5:7])
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    return sorted(out)


def _mes(conn, kpi: str, mes: str, scope: list[int]):
    from app.kpis import kpi as _k
    r = _k(conn, kpi, mes + "-01", mes + "-28", scope)
    return r["value"]


def _agua_luz(conn, mes: str, scope: list[int]) -> float:
    ph = ",".join("?" for _ in scope)
    r = conn.execute(f"SELECT COALESCE(SUM(monto_total),0) FROM servicios_basicos WHERE periodo=? AND tipo_servicio IN ('Agua','Luz') AND id_sucursal IN ({ph})", [mes] + scope).fetchone()
    return float(r[0] or 0)


def _cartera_vencida(conn, ref: str, scope: list[int]) -> float:
    from app.kpis import foto as _f
    return float(_f(conn, ref, scope)["vencida"] or 0)


def _sat_n(conn, mes: str, scope: list[int]):
    ph = ",".join("?" for _ in scope)
    r = conn.execute(f"SELECT AVG(CASE WHEN satisfaccion_cliente<>0 THEN satisfaccion_cliente END), COUNT(*), COALESCE(SUM(costo_compensacion),0) FROM quejas_reclamos WHERE substr(fecha_reclamo,1,7)=? AND id_sucursal IN ({ph})", [mes] + scope).fetchone()
    return (float(r[0]) if r[0] is not None else None), int(r[1]), float(r[2] or 0)


def valor_regla(conn, regla: dict, mes: str) -> tuple[float | None, dict]:
    """Calcula el valor de la regla para un mes. Devuelve (valor, extra)."""
    scope = regla.get("sucursales", [])
    tipo = regla.get("tipo", "valor")
    if regla.get("kpi") in ("satisfaccion_promedio", "compensaciones_clientes"):
        v, n, comp = _sat_n(conn, mes, scope)
        if regla["kpi"] == "satisfaccion_promedio":
            return v, {"n": n, "compensaciones": comp}
        return comp or None, {"n": n}
    if tipo == "variacion_mom":
        base = _agua_luz(conn, mes, scope) if regla.get("medida") == "agua_luz" else None
        ant = meses_hasta(mes, 2)[0]
        base_ant = _agua_luz(conn, ant, scope) if regla.get("medida") == "agua_luz" else None
        if not base_ant:
            return None, {}
        return round(100 * (base - base_ant) / base_ant, 1), {"actual": base, "anterior": base_ant}
    if tipo == "snapshot":
        return _cartera_vencida(conn, mes + "-28", scope), {}
    if regla["kpi"] == "satisfaccion_promedio":
        v, n, comp = _sat_n(conn, mes, scope)
        return v, {"n": n, "compensaciones": comp}
    if regla["kpi"] == "compensaciones_clientes":
        v, n, comp = _sat_n(conn, mes, scope)
        return comp or None, {"n": n}
    return _mes(conn, regla["kpi"], mes, scope), {}


def cumple(valor: float | None, regla: dict, extra: dict) -> bool:
    if valor is None:
        return False
    if regla.get("min_n") and extra.get("n", 0) < regla["min_n"]:
        return False
    if regla.get("cond") == "<":
        return valor < regla["umbral"]
    return valor > regla["umbral"]


def evaluar_mes(conn, mes: str, registrar: bool = True) -> list[dict]:
    """Evalua las reglas al cierre del mes. Solo registra transiciones nuevas."""
    _asegura(conn)
    nuevos = []
    for rid, r in reglas().items():
        valor, extra = valor_regla(conn, r, mes)
        if not cumple(valor, r, extra):
            continue
        ant = meses_hasta(mes, 2)[0]
        v_ant, e_ant = valor_regla(conn, r, ant)
        if cumple(v_ant, r, e_ant):
            continue
        if conn.execute("SELECT COUNT(*) FROM alertas_disparadas WHERE regla=? AND periodo=? AND sucursal=?",
                        (rid, mes, ",".join(map(str, r.get("sucursales", []))))).fetchone()[0]:
            continue
        nuevos.append({"regla": rid, "kpi": r.get("kpi") or r.get("medida"), "valor": valor,
                       "umbral": r["umbral"], "sucursales": r.get("sucursales", []), "periodo": mes,
                       "mensaje": r.get("mensaje", rid)})
        if registrar:
            conn.execute("INSERT INTO alertas_disparadas (ts, regla, kpi, sucursal, valor, umbral, periodo, vista) VALUES (?,?,?,?,?,?,?,0)",
                         (datetime.now(timezone.utc).isoformat(), rid, r.get("kpi") or r.get("medida"),
                          ",".join(map(str, r.get("sucursales", []))), valor, r["umbral"], mes))
    if registrar and nuevos:
        conn.commit()
    return nuevos


def _asegura(conn) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS alertas_disparadas (
      id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, regla TEXT NOT NULL,
      kpi TEXT, sucursal TEXT, valor REAL, umbral REAL, periodo TEXT NOT NULL, vista INTEGER NOT NULL DEFAULT 0)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS informes_programados (
      id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL, filtros TEXT NOT NULL DEFAULT '{}',
      frecuencia TEXT NOT NULL CHECK (frecuencia IN ('semanal','mensual')), hora TEXT NOT NULL DEFAULT '07:00',
      dia INTEGER, activo INTEGER NOT NULL DEFAULT 1, ultimo TEXT)""")
    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(report_log)").fetchall()}
        if "hechos_sha" not in cols:
            conn.execute("ALTER TABLE report_log ADD COLUMN hechos_sha TEXT")
    except Exception:
        pass
    conn.commit()


def ejecutar_programados(conn, ahora: datetime | None = None) -> list[int]:
    """Crea borradores vencidos (semanales/mensuales). Nunca envia nada solo."""
    from app.audit import registra
    _asegura(conn)
    ahora = ahora or datetime.now(timezone.utc)
    creados = []
    for r in conn.execute("SELECT * FROM informes_programados WHERE activo=1"):
        filtros = json.loads(r["filtros"] or "{}")
        if r["frecuencia"] == "mensual":
            y, m = ahora.year, ahora.month - 1
            if m == 0:
                m, y = 12, y - 1
            periodo = f"{y:04d}-{m:02d}"
            clave = ("mensual", periodo)
        else:
            ini = (ahora - timedelta(days=7)).date().isoformat()[:10]
            periodo = ini
            clave = ("semanal", periodo)
        if r["ultimo"] == f"{clave[0]}:{clave[1]}":
            continue
        if ahora.strftime("%H:%M") < r["hora"]:
            continue
        from app.informes import armar_paquete, guarda_texto, huella, redacta
        from app.chat_routes import prompt_actual
        paquete = armar_paquete(conn, r["tipo"], filtros)
        sha = huella(paquete)
        version, sistema = prompt_actual()
        try:
            texto = redacta(conn, paquete, "sistema", sistema, version)["texto"]
        except Exception:
            texto = "Borrador automático pendiente de redacción con IA."
        cur = conn.execute("INSERT INTO report_log (ts, username, title, status, path, hechos_sha) VALUES (?,?,?,?,?,?)",
                           (ahora.isoformat(), "sistema", r["tipo"] + " " + periodo, "borrador", "", sha))
        rid = int(cur.lastrowid)
        titulo_prog = r["tipo"] + " " + periodo
        d = guarda_texto(rid, titulo_prog, texto, paquete, sha, [], "sistema", None, 1)
        conn.execute("UPDATE report_log SET path=? WHERE id=?", (str(d), rid))
        ultimo = clave[0] + ":" + clave[1]
        conn.execute("UPDATE informes_programados SET ultimo=? WHERE id=?", (ultimo, r["id"]))
        conn.commit()
        try:
            registra(conn, "sistema", "informe_programado", str(rid), f"{r['tipo']} {periodo}", "")
        except Exception:
            pass
        creados.append(rid)
    return creados


_hilo = None


def arranca_planificador() -> None:
    """Hilo interno: revisa alertas e informes cada 60 segundos."""
    global _hilo
    if _hilo and _hilo.is_alive():
        return

    def bucle():
        from app.db import connect as _cx
        while True:
            try:
                conn = _cx(settings.db_path)
                try:
                    hoy = datetime.now(timezone.utc).date().isoformat()[:7]
                    evaluar_mes(conn, hoy)
                    ejecutar_programados(conn)
                finally:
                    conn.close()
            except Exception as e:
                log.warning("planificador: %s", e)
            time.sleep(60)

    _hilo = threading.Thread(target=bucle, daemon=True)
    _hilo.start()


def avisar_por_correo_si_toca(regla_id: str, novedad: dict) -> None:
    r = reglas().get(regla_id, {})
    if not r.get("avisar") or not settings.smtp_host:
        return
    import smtplib as _s
    from email.message import EmailMessage as _M
    m = _M()
    m["Subject"] = f"[Branch AI Assistant] Alerta: {regla_id}"
    m["From"] = settings.smtp_from
    m["To"] = ", ".join(r.get("avisa_a", []))
    m.set_content(f"Regla {regla_id}: {novedad.get('mensaje')} (valor {novedad.get('valor')}, umbral {r.get('umbral')}, periodo {novedad.get('periodo')}). Texto fijo, sin contenido de IA.")
    try:
        with _s.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as cli:
            import ssl
            cli.starttls(context=ssl.create_default_context())
            cli.login(settings.smtp_user, settings.smtp_password)
            cli.send_message(m)
    except Exception as e:
        log.warning("alerta por correo no enviada: %s", e)
