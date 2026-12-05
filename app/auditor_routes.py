"""Panel del auditor: hallazgos, seguimiento, muestreo y meses cerrados."""
import csv
import hashlib
import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.audit import registra
from app.auditor import evaluar, muestra
from app.auth_routes import get_db, require_csrf, require_login, require_role
from app.config import settings
from app.salida import filas_seguras, hallazgos_para

router = APIRouter()
ESTADOS = ("Abierto", "Plan de acción", "En curso", "Cerrado", "Verificado")


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat()


def sincronizar(conn, ref: str | None = None) -> list[dict]:
    """Cruza reglas con la tabla: crea Abiertos, reabre Cerrados/Verificados que reaparecen."""
    nuevos = evaluar(conn, ref)
    salida = []
    for h in nuevos:
        fila = conn.execute("SELECT * FROM hallazgos WHERE clave=?", (h["clave"],)).fetchone()
        if not fila:
            conn.execute("INSERT INTO hallazgos (clave, regla, manual, gravedad, estado, creado_ts, actualizado_ts) VALUES (?,?,?,?,?,?,?)",
                         (h["clave"], h["regla"], h["manual"], h["gravedad"], "Abierto", _ahora(), _ahora()))
            fila = conn.execute("SELECT * FROM hallazgos WHERE clave=?", (h["clave"],)).fetchone()
        elif fila["estado"] in ("Cerrado", "Verificado"):
            conn.execute("UPDATE hallazgos SET estado='En curso', nota=?, actualizado_ts=? WHERE id=?",
                         ((fila["nota"] or "") + " [reapareció en la carga]", _ahora(), fila["id"]))
            fila = conn.execute("SELECT * FROM hallazgos WHERE id=?", (fila["id"],)).fetchone()
        salida.append({**dict(fila), **{"resumen": h["resumen"], "filas": h["filas"], "n": h["n"]}})
    conn.commit()
    return salida


@router.get("/api/auditoria/hallazgos")
def hallazgos(ref: str | None = None, motivo: str = "", user: dict = Depends(require_login), conn=Depends(get_db)):
    hs = hallazgos_para(conn, user, sincronizar(conn, ref), motivo or None)
    return {"hallazgos": hs, "datos_al": _ref_datos(conn)}


def _ref_datos(conn) -> str:
    try:
        u = conn.execute("SELECT MAX(ts) FROM upload_log WHERE status='ok'").fetchone()[0]
        return (u or "")[:10]
    except Exception:
        return ""


@router.get("/api/auditoria/contadores")
def contadores(user: dict = Depends(require_login), conn=Depends(get_db)):
    hs = sincronizar(conn)
    por = {"alta": 0, "media": 0, "baja": 0, "info": 0}
    for h in hs:
        por[h["gravedad"]] = por.get(h["gravedad"], 0) + 1
    return {"contadores": por, "total": len(hs)}


class CambioEstado(BaseModel):
    estado: str
    responsable: str | None = None
    compromiso: str | None = None
    plan: str | None = None
    nota: str = ""


@router.post("/api/hallazgos/{hid}/estado")
def cambia_estado(hid: int, datos: CambioEstado, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    if user["role"] not in ("admin", "auditor"):
        raise HTTPException(403, "No tienes permiso")
    if datos.estado not in ESTADOS:
        raise HTTPException(400, "Estado inválido")
    if datos.estado == "Verificado" and user["role"] != "auditor":
        raise HTTPException(403, "Solo un auditor pasa a Verificado")
    fila = conn.execute("SELECT * FROM hallazgos WHERE id=?", (hid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe")
    conn.execute("UPDATE hallazgos SET estado=?, responsable=COALESCE(?,responsable), compromiso=COALESCE(?,compromiso), plan=COALESCE(?,plan), nota=?, actualizado_ts=? WHERE id=?",
                 (datos.estado, datos.responsable, datos.compromiso, datos.plan,
                  ((fila["nota"] or "") + f"\n[{user['username']}->{datos.estado}] {datos.nota}").strip(), _ahora(), hid))
    conn.commit()
    registra(conn, user["username"], "hallazgo_estado", fila["clave"], f"{fila['estado']}->{datos.estado} {datos.nota}", "")
    return {"ok": True}


class Revision(BaseModel):
    nota: str = ""


@router.post("/api/hallazgos/{hid}/revision")
def marcar_revisado(hid: int, datos: Revision, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    if user["role"] not in ("admin", "auditor"):
        raise HTTPException(403, "No tienes permiso")
    fila = conn.execute("SELECT * FROM hallazgos WHERE id=?", (hid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe")
    conn.execute("UPDATE hallazgos SET nota=?, actualizado_ts=? WHERE id=?",
                 (((fila["nota"] or "") + f"\n[revisado por {user['username']}] {datos.nota}").strip(), _ahora(), hid))
    conn.commit()
    registra(conn, user["username"], "hallazgo_revisado", fila["clave"], datos.nota, "")
    return {"ok": True}


@router.post("/api/hallazgos/{hid}/evidencia")
def sube_evidencia(hid: int, archivo: UploadFile = File(...), user: dict = Depends(require_csrf), conn=Depends(get_db)):
    if user["role"] not in ("admin", "auditor"):
        raise HTTPException(403, "No tienes permiso")
    fila = conn.execute("SELECT * FROM hallazgos WHERE id=?", (hid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe")
    contenido = archivo.file.read()
    sha = hashlib.sha256(contenido).hexdigest()
    dest = settings.upload_dir / "evidencias"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / sha).write_bytes(contenido)
    conn.execute("UPDATE hallazgos SET evidencia_path=?, evidencia_sha=?, actualizado_ts=? WHERE id=?",
                 (str(dest / sha), sha, _ahora(), hid))
    conn.commit()
    registra(conn, user["username"], "hallazgo_evidencia", fila["clave"], f"sha={sha[:12]}", "")
    return {"ok": True, "sha256": sha}


@router.get("/api/auditoria/muestra")
def saca_muestra(tabla: str, n: int = Query(10, ge=1, le=200), semilla: int = 1, modo: str = "aleatoria",
                 motivo: str = "", user: dict = Depends(require_login), conn=Depends(get_db)):
    if user["role"] not in ("admin", "auditor"):
        raise HTTPException(403, "No tienes permiso")
    try:
        m = muestra(conn, tabla, n, semilla, modo if modo in ("aleatoria", "monto") else "aleatoria")
    except KeyError:
        raise HTTPException(404, "Tabla desconocida")
    m["filas"] = filas_seguras(conn, user, tabla, m["filas"], motivo or None)
    return m


@router.get("/api/auditoria/exportar")
def exporta(user: dict = Depends(require_login), conn=Depends(get_db)):
    hs = hallazgos_para(conn, user, sincronizar(conn))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["clave", "regla", "manual", "gravedad", "estado", "responsable", "resumen", "n"])
    for h in hs:
        w.writerow([h["clave"], h["regla"], h["manual"], h["gravedad"], h["estado"], h.get("responsable") or "", h["resumen"], h["n"]])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=hallazgos.csv"})


@router.get("/api/periodos")
def lista_periodos(user: dict = Depends(require_login), conn=Depends(get_db)):
    try:
        filas = conn.execute("SELECT mes, cerrado_por, motivo, ts FROM periodos_cerrados ORDER BY mes").fetchall()
    except Exception:
        filas = []
    return {"cerrados": [dict(r) for r in filas]}


class Cierra(BaseModel):
    mes: str
    motivo: str = ""


@router.post("/api/periodos/cerrar")
def cierra(m: Cierra, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    if user["role"] != "admin":
        raise HTTPException(403, "No tienes permiso")
    conn.execute("INSERT OR IGNORE INTO periodos_cerrados (mes, cerrado_por, motivo, ts) VALUES (?,?,?,?)",
                 (m.mes[:7], user["username"], m.motivo, _ahora()))
    conn.commit()
    registra(conn, user["username"], "cierre_mes", m.mes[:7], m.motivo, "")
    return {"ok": True}


def meses_cerrados(conn) -> list[str]:
    try:
        return [r[0] for r in conn.execute("SELECT mes FROM periodos_cerrados")]
    except Exception:
        return []


FECHAS_POR_TABLA = {"facturacion_clientes": ["fecha_emision"], "compras_insumos": ["fecha_compra"],
                    "servicios_basicos": ["periodo"], "eventos_mantenimiento": ["fecha_inicio"],
                    "quejas_reclamos": ["fecha_reclamo"], "asistencia_personal": ["fecha"],
                    "empleados": ["fecha_ingreso"], "inventario_equipos": ["fecha_compra"]}


def meses_afectados(tabla: str, filas: list[dict]) -> set[str]:
    """Meses YYYY-MM tocados por las filas (para control de mes cerrado)."""
    cols = FECHAS_POR_TABLA.get(tabla, [])
    out = set()
    for r in filas:
        for c in cols:
            v = str(r.get(c) or "")
            if len(v) >= 7 and v[4] == "-":
                out.add(v[:7])
    return out
