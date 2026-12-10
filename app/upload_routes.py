"""Subida de archivos: vista previa, confirmacion, deshacer, plantillas y eventos en vivo."""
import asyncio
import hashlib
import json
import logging
import os
import secrets
import threading
import time
import zipfile
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from pydantic import BaseModel

from app.audit import registra
from app.auth_routes import get_db, require_csrf, require_login, require_role
from app.config import settings
from app.contracts import load_contracts
from app.contracts import validate_rows as valida_filas
from app.db import connect
from app.etl_load import load_table
from app.etl_reader import read_upload

log = logging.getLogger(__name__)

router = APIRouter()
VISTAS: dict[str, dict] = {}
VISTAS_LOCK = threading.Lock()
VISTAS_TTL_S = 30 * 60  # 30 min: evita llenar RAM con previews abandonados
VISTAS_MAX = 50
COLAS: list[asyncio.Queue] = []


def _asegura_columnas(conn) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(upload_log)").fetchall()}
    if "is_test" not in cols:
        conn.execute("ALTER TABLE upload_log ADD COLUMN is_test INTEGER NOT NULL DEFAULT 0")
    if "undo_path" not in cols:
        conn.execute("ALTER TABLE upload_log ADD COLUMN undo_path TEXT")
    if "repaired" not in cols:
        conn.execute("ALTER TABLE upload_log ADD COLUMN repaired INTEGER NOT NULL DEFAULT 0")
    conn.commit()


def _ids_conocidos(conn) -> dict[str, set]:
    contratos = load_contracts()
    ids: dict[str, set] = {t: set() for t in contratos}
    for t in contratos:
        pk = contratos[t]["primary_key"]
        try:
            for (v,) in conn.execute(f'SELECT "{pk}" FROM "{t}"'):
                if v is not None:
                    ids[t].add(v)
        except Exception:
            pass
    return ids


def _limpio(nombre: str) -> str:
    base = Path(nombre or "archivo").name
    return "".join(c for c in base if c.isalnum() or c in "._-")[:80] or "archivo"


def _es_prueba(nombre: str, marca: str | None) -> bool:
    if marca is not None:
        return marca.lower() in ("1", "true", "on", "si", "sí")
    return "synthetic" in (nombre or "").lower()


@router.post("/api/upload/preview")
def vista_previa(archivo: UploadFile = File(...), tabla: str | None = Form(None),
                es_prueba: str | None = Form(None),
                user: dict = Depends(require_csrf), conn=Depends(get_db)):
    if user["role"] not in ("admin", "analista"):
        raise HTTPException(403, "No tienes permiso")
    contenido = archivo.file.read()
    nombre = _limpio(archivo.filename or "archivo")
    if len(contenido) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"Archivo muy grande (máximo {settings.max_upload_mb} MB)")
    suf = Path(nombre).suffix.lower()
    if suf not in (".csv", ".xlsx"):
        raise HTTPException(400, "Solo se aceptan .csv y .xlsx")
    if suf == ".xlsx":
        if not zipfile.is_zipfile(BytesIO(contenido)):
            det, filas, errores, avisos = read_upload(nombre, contenido, tabla)
            return _responde(nombre, contenido, det, filas, errores, avisos, conn, user, es_prueba)
        with zipfile.ZipFile(BytesIO(contenido)) as z:
            if len(z.namelist()) > 50:
                raise HTTPException(400, "Excel inválido")
            if sum(i.file_size for i in z.infolist()) > 200 * 1024 * 1024:
                raise HTTPException(400, "Excel descomprimido muy grande")
        try:
            import openpyxl
            libro = openpyxl.load_workbook(BytesIO(contenido), read_only=True, data_only=False)
            for hoja in libro.worksheets:
                if hoja.max_row and hoja.max_row > 100000:
                    raise HTTPException(400, "Demasiadas filas (máximo 100.000)")
                break
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(400, "No es un Excel válido")
    det, filas, errores, avisos = read_upload(nombre, contenido, tabla)
    return _responde(nombre, contenido, det, filas, errores, avisos, conn, user, es_prueba)


def _responde(nombre, contenido, det, filas, errores_archivo, avisos_rep, conn, user, es_prueba):
    sha = hashlib.sha256(contenido).hexdigest()
    prueba = _es_prueba(nombre, es_prueba)
    errores = list(errores_archivo)
    avisos = list(avisos_rep)
    limpias: list[dict] = []
    if det and not any(e["code"] in ("UNKNOWN_TABLE", "MISSING_COLUMN", "NOT_A_SPREADSHEET") for e in errores_archivo):
        limpias, e2, a2 = valida_filas(det, filas, _ids_conocidos(conn))
        errores += e2
        avisos += a2
    perfil = {"columnas": [c["name"] for c in load_contracts()[det]["columns"]]} if det else {"columnas": []}
    pid = secrets.token_urlsafe(16)
    n_rep = sum(1 for a in avisos if a["code"] == "REPAIRED")
    with VISTAS_LOCK:
        # Expira previews viejos y limita cantidad: evita DoS de memoria.
        ahora = time.time()
        for k in [k for k, v in VISTAS.items() if ahora - v.get("ts", ahora) > VISTAS_TTL_S]:
            VISTAS.pop(k, None)
        while len(VISTAS) >= VISTAS_MAX:
            VISTAS.pop(next(iter(VISTAS)), None)
        VISTAS[pid] = {"tabla": det, "filas": filas, "limpias": limpias, "nombre": nombre,
                       "sha": sha, "contenido": contenido, "prueba": prueba, "usuario": user["username"],
                       "repaired": n_rep, "ts": ahora}
    return {"id": pid, "table": det, "filename": nombre, "sha256": sha,
            "rows_read": len(filas), "rows_ok": len(limpias),
            "repaired": n_rep,
            "errors": errores[:200], "total_errors": len(errores),
            "warnings": avisos[:200], "total_warnings": len(avisos),
            "profile": perfil, "can_commit": len(errores) == 0 and det is not None, "is_test": prueba}


class Confirma(BaseModel):
    preview_id: str
    mode: str = "append"
    is_test: bool | None = None
    motivo: str = ""


@router.post("/api/upload/commit")
def confirma(datos: Confirma, request: Request, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    if user["role"] not in ("admin", "analista"):
        raise HTTPException(403, "No tienes permiso")
    if datos.mode not in ("append", "upsert", "replace"):
        raise HTTPException(400, "Modo inválido")
    if datos.mode == "replace" and user["role"] != "admin":
        raise HTTPException(403, "No tienes permiso")
    with VISTAS_LOCK:
        vista = VISTAS.get(datos.preview_id)
    if not vista:
        raise HTTPException(404, "Vista previa vencida, vuelve a subir el archivo")
    tabla = vista["tabla"]
    prueba = datos.is_test if datos.is_test is not None else vista["prueba"]
    limpias, errores, _av = valida_filas(tabla, vista["filas"], _ids_conocidos(conn))
    if errores:
        raise HTTPException(400, "Hay errores. Corrige el archivo y vuelve a subirlo")
    reparadas = vista.get("repaired", 0)
    try:
        from app.auditor_routes import meses_afectados, meses_cerrados
        choca = sorted(set(meses_afectados(tabla, limpias)) & set(meses_cerrados(conn)))
        if choca and (user["role"] != "admin" or not (datos.motivo or "").strip()):
            raise HTTPException(400, f"Mes cerrado ({', '.join(choca)}): solo un admin con motivo puede cambiarlo")
    except HTTPException:
        raise
    except Exception:
        pass
    _asegura_columnas(conn)
    contratos = load_contracts()
    pk = contratos[tabla]["primary_key"]
    es_int = next(c["type"] for c in contratos[tabla]["columns"] if c["name"] == pk) == "integer"
    nuevas = {r[pk] for r in limpias}
    antes: dict[str, dict | None] = {}
    if datos.mode == "replace":
        for r in conn.execute(f'SELECT * FROM "{tabla}"'):
            antes[str(r[pk])] = dict(r)
        for v in nuevas:
            antes.setdefault(str(v), None)
    else:
        if nuevas:
            marc = ",".join("?" for _ in nuevas)
            for r in conn.execute(f'SELECT * FROM "{tabla}" WHERE "{pk}" IN ({marc})', list(nuevas)):
                antes[str(r[pk])] = dict(r)
            for v in nuevas:
                antes.setdefault(str(v), None)
    subidos = load_table(conn, tabla, limpias, mode=datos.mode)
    ts = datetime.now(timezone.utc).isoformat()
    cur = conn.execute("INSERT INTO upload_log (ts, username, filename, sha256, table_name, mode, rows_read, rows_loaded, status, is_test, repaired) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (ts, user["username"], vista["nombre"], vista["sha"], tabla, datos.mode, len(vista["filas"]), subidos, "ok", 1 if prueba else 0, reparadas))
    uid = int(cur.lastrowid)
    uploads = Path(settings.upload_dir).resolve()
    # Evita path traversal via .env: upload_dir debe estar dentro del proyecto.
    raiz = Path(__file__).resolve().parent.parent.resolve()
    if uploads != raiz and raiz not in uploads.parents:
        raise HTTPException(400, "Carpeta de subidas invalida")
    uploads.mkdir(parents=True, exist_ok=True)
    destino = uploads / f"{vista['sha']}{Path(vista['nombre']).suffix.lower()}"
    destino.write_bytes(vista["contenido"])
    try:
        os.chmod(destino, 0o600)
    except Exception as e:
        # En Windows chmod es no-op: se informa en vez de silenciar.
        log.debug("chmod %s: %s", destino, e)
    snap = {"tabla": tabla, "mode": datos.mode, "pk": pk, "es_int": es_int, "antes": antes}
    ruta_snap = uploads / f"undo_{uid}.json"
    ruta_snap.write_text(json.dumps(snap, ensure_ascii=False, default=str), encoding="utf-8")
    try:
        os.chmod(ruta_snap, 0o600)
    except Exception as e:
        log.debug("chmod %s: %s", ruta_snap, e)
    conn.execute("UPDATE upload_log SET undo_path=? WHERE id=?", (str(ruta_snap), uid))
    if prueba:
        conn.execute("CREATE TABLE IF NOT EXISTS _meta(clave TEXT PRIMARY KEY, valor TEXT)")
        conn.execute("INSERT OR REPLACE INTO _meta(clave, valor) VALUES ('test_data','1')")
    conn.commit()
    registra(conn, user["username"], "subida", tabla, f"archivo={vista['nombre']} filas={subidos} sha={vista['sha'][:12]}", "")
    with VISTAS_LOCK:
        VISTAS.pop(datos.preview_id, None)
    try:
        from app.alertas import evaluar_mes
        from app.auditor_routes import meses_afectados
        for _m in sorted(set(meses_afectados(tabla, limpias))):
            evaluar_mes(conn, _m)
    except Exception as e:
        log.warning("evaluar_mes tras subida: %s", e)
    try:
        from app.kpi_routes import bump_kpis
        bump_kpis()
    except Exception as e:
        log.warning("bump_kpis: %s", e)
    try:
        from app.config import settings as _cfg
        if _cfg.powerbi_auto and _cfg.powerbi_salt:
            from app import powerbi_export as _px
            _px.exporta(conn)
    except Exception as e:
        log.warning("powerbi_auto: %s", e)
    aviso = {"tipo": "datos_actualizados", "tabla": tabla, "filas": subidos, "ts": time.time()}
    for q in list(COLAS):
        try:
            q.put_nowait(aviso)
        except Exception:
            pass
    return {"ok": True, "upload_id": uid, "tabla": tabla, "filas": subidos, "is_test": prueba}


@router.post("/api/upload/undo/{uid}")
def deshace(uid: int, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    if user["role"] not in ("admin", "analista"):
        raise HTTPException(403, "No tienes permiso")
    _asegura_columnas(conn)
    fila = conn.execute("SELECT * FROM upload_log WHERE id=?", (uid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe esa carga")
    snap_path = fila["undo_path"] if "undo_path" in fila.keys() else None
    if not snap_path or not Path(snap_path).exists():
        raise HTTPException(404, "Sin copia para deshacer")
    snap = json.loads(Path(snap_path).read_text(encoding="utf-8"))
    tabla, pk, es_int = snap["tabla"], snap["pk"], snap["es_int"]
    contratos = load_contracts()
    cols = [c["name"] for c in contratos[tabla]["columns"]]
    deseadas = {k: v for k, v in snap["antes"].items() if v is not None}
    with conn:
        for k, reg in snap["antes"].items():
            v = int(k) if es_int else k
            if reg is None:
                conn.execute(f'DELETE FROM "{tabla}" WHERE "{pk}"=?', (v,))
                continue
            lug = ", ".join(f'"{c}"' for c in cols)
            par = ", ".join(f":{c}" for c in cols)
            act = ", ".join(f'"{c}"=excluded."{c}"' for c in cols if c != pk)
            conn.execute(f'INSERT INTO "{tabla}" ({lug}) VALUES ({par}) ON CONFLICT("{pk}") DO UPDATE SET {act}',
                         {c: reg.get(c) for c in cols})
        conn.execute("UPDATE upload_log SET status='deshecha' WHERE id=?", (uid,))
    registra(conn, user["username"], "deshace_carga", tabla, f"upload={uid}", "")
    try:
        from app.kpi_routes import bump_kpis
        bump_kpis()
    except Exception:
        pass
    return {"ok": True, "mensaje": "Carga deshecha"}


@router.get("/api/upload/template/{tabla}")
def plantilla(tabla: str, user: dict = Depends(require_login), conn=Depends(get_db)):
    contratos = load_contracts()
    if tabla not in contratos:
        raise HTTPException(404, "Tabla desconocida")
    cols = contratos[tabla]["columns"]
    libro = Workbook()
    hoja = libro.active
    hoja.title = tabla[:31]
    hoja.append([c["name"] for c in cols])
    for celda in hoja[1]:
        celda.font = Font(bold=True)
        celda.fill = PatternFill("solid", fgColor="D9D9D9")
    ejemplo = _fila_ejemplo(conn, tabla, cols)
    hoja.append(ejemplo)
    from openpyxl.utils import get_column_letter
    for i, c in enumerate(cols, 1):
        # documentos (cedula, RUC) como texto para que Excel no quite el cero
        if c["type"] == "id_text":
            hoja.column_dimensions[get_column_letter(i)].number_format = "@"
    for c in cols:
        if c.get("allowed"):
            dv = DataValidation(type="list", formula1='"' + ",".join(str(v) for v in c["allowed"]) + '"', allow_blank=not c.get("required"))
            letra = chr(65 + [x["name"] for x in cols].index(c["name"])) if len(cols) <= 26 else None
            hoja.add_data_validation(dv)
            if letra:
                dv.add(f"{letra}2:{letra}1000")
    inst = libro.create_sheet("Instrucciones")
    inst.append(["Columna", "Tipo", "Obligatoria", "Valores permitidos"])
    for c in cols:
        inst.append([c["name"], c["type"], "sí" if c.get("required") else "no", ", ".join(str(v) for v in c.get("allowed", []))])
    buf = BytesIO()
    libro.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f"attachment; filename=plantilla_{tabla}.xlsx"})


def _fila_ejemplo(conn, tabla, cols) -> list:
    contratos = load_contracts()
    salida = []
    for c in cols:
        nombre, tipo = c["name"], c["type"]
        if c.get("allowed"):
            salida.append(c["allowed"][0])
            continue
        ref = c.get("references")
        if ref:
            pk = contratos[ref]["primary_key"]
            try:
                f = conn.execute(f'SELECT "{pk}" FROM "{ref}" LIMIT 1').fetchone()
                salida.append(f[0] if f else 1)
                continue
            except Exception:
                salida.append(1)
                continue
        if tipo == "integer":
            salida.append(1)
        elif tipo == "id_text":
            # documento con largo fijo: digitos del largo del contrato
            salida.append("1" * int(c.get("largo", 10)))
        elif tipo == "number":
            salida.append(1.00)
        elif nombre == "mes":
            salida.append("2027-01")
        elif tipo == "date":
            salida.append("2026-01-15")
        elif tipo == "datetime":
            salida.append("2026-01-15 10:00")
        elif tipo == "time":
            salida.append("08:00")
        else:
            salida.append("Ejemplo")
    return salida


@router.get("/api/events")
async def eventos(request: Request, user: dict = Depends(require_login)):
    async def genera():
        q: asyncio.Queue = asyncio.Queue()
        COLAS.append(q)
        try:
            yield ": conectado\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=20)
                    yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": vivo\n\n"
        finally:
            if q in COLAS:
                COLAS.remove(q)
    return StreamingResponse(genera(), media_type="text/event-stream")


@router.get("/api/status/test-data")
def estado_prueba(user: dict = Depends(require_login), conn=Depends(get_db)):
    try:
        f = conn.execute("SELECT valor FROM _meta WHERE clave='test_data'").fetchone()
        if f and f[0] == "1":
            return {"test_data": True}
    except Exception:
        pass
    try:
        _asegura_columnas(conn)
        n = conn.execute("SELECT COUNT(*) FROM upload_log WHERE is_test=1").fetchone()[0]
        return {"test_data": n > 0}
    except Exception:
        return {"test_data": False}


@router.get("/api/status/rango")
def rango_datos(user: dict = Depends(require_login), conn=Depends(get_db)):
    """Primer y ultimo mes con datos (AAAA-MM), para el periodo por defecto.

    Respeta la sucursal del usuario. Une las fechas de facturacion, compras,
    asistencia y mantenimiento. Si no hay datos devuelve nulls.
    """
    from app.auth_routes import branch_scope
    scope = branch_scope(user)
    cond = ""
    params: list = []
    if scope:
        cond = " WHERE id_sucursal IN ({})".format(",".join("?" for _ in scope))
        params = list(scope)
    meses: list[str] = []
    consultas = [
        ("facturacion_clientes", "substr(fecha_emision,1,7)"),
        ("compras_insumos", "substr(fecha_compra,1,7)"),
        ("asistencia_personal", "substr(fecha,1,7)"),
        ("eventos_mantenimiento", "substr(fecha_inicio,1,7)"),
    ]
    for tabla, expr in consultas:
        try:
            cols = {r[1] for r in conn.execute(f'PRAGMA table_info("{tabla}")').fetchall()}
            if "id_sucursal" not in cols:
                filas = conn.execute(
                    f'SELECT DISTINCT {expr} AS m FROM "{tabla}" WHERE {expr} GLOB \'????-??\'').fetchall()
            else:
                filas = conn.execute(
                    f'SELECT DISTINCT {expr} AS m FROM "{tabla}"{cond} AND {expr} GLOB \'????-??\''
                    if cond else
                    f'SELECT DISTINCT {expr} AS m FROM "{tabla}" WHERE {expr} GLOB \'????-??\'',
                    params).fetchall()
            meses += [r[0] for r in filas if r[0]]
        except Exception:
            continue
    meses = sorted(set(meses))
    if not meses:
        return {"desde": None, "hasta": None}
    return {"desde": meses[0], "hasta": meses[-1]}
