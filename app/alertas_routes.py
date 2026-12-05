"""Alertas e informes programados: campana, reglas editables y planificador."""
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.alertas import _asegura, ejecutar_programados, evaluar_mes, reglas
from app.auth_routes import get_db, require_csrf, require_login

router = APIRouter()


@router.get("/api/alertas")
def campana(user: dict = Depends(require_login), conn=Depends(get_db)):
    from app.auth_routes import branch_scope as _bs
    _asegura(conn)
    filas = conn.execute("SELECT id, ts, regla, kpi, sucursal, valor, umbral, periodo, vista FROM alertas_disparadas ORDER BY ts DESC LIMIT 50").fetchall()
    scope = _bs(user)
    sal = []
    for r in filas:
        d = dict(r)
        if scope is not None and d.get("sucursal"):
            try:
                toca = {int(x) for x in str(d["sucursal"]).split(",") if x.strip()}
            except ValueError:
                toca = set()
            if toca and toca.isdisjoint(scope):
                continue
        sal.append(d)
    n = sum(1 for d in sal if not d["vista"])
    return {"pendientes": n, "alertas": sal}


@router.post("/api/alertas/vista")
def marcar_vistas(user: dict = Depends(require_login), conn=Depends(get_db)):
    _asegura(conn)
    conn.execute("UPDATE alertas_disparadas SET vista=1")
    conn.commit()
    return {"ok": True}


@router.get("/api/alertas/reglas")
def ver_reglas(user: dict = Depends(require_login)):
    return {"reglas": reglas()}


class ReglasIn(BaseModel):
    reglas: dict


@router.put("/api/alertas/reglas")
def guarda_reglas(datos: ReglasIn, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    from app.auth_routes import require_role  # noqa
    if user["role"] != "admin":
        raise HTTPException(403, "No tienes permiso")
    from app.alertas import REGLAS_PATH
    from app.audit import registra
    doc = json.loads(REGLAS_PATH.read_text(encoding="utf-8"))
    for rid, r in datos.reglas.items():
        if not isinstance(r, dict) or "umbral" not in r:
            raise HTTPException(400, f"Regla inválida: {rid}")
    doc["alertas"] = datos.reglas
    REGLAS_PATH.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    registra(conn, user["username"], "cambio_reglas_alertas", "", "", "")
    return {"ok": True}


class ProgIn(BaseModel):
    tipo: str = "mensual"
    filtros: dict = {}
    frecuencia: str = "mensual"
    hora: str = "07:00"
    dia: int | None = None
    activo: int = 1


@router.get("/api/informes-programados")
def lista_prog(user: dict = Depends(require_login), conn=Depends(get_db)):
    _asegura(conn)
    return {"programados": [dict(r) for r in conn.execute("SELECT * FROM informes_programados ORDER BY id")]}


@router.post("/api/informes-programados")
def crea_prog(datos: ProgIn, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    if user["role"] not in ("admin", "gerente"):
        raise HTTPException(403, "No tienes permiso")
    if datos.frecuencia not in ("semanal", "mensual"):
        raise HTTPException(400, "Frecuencia inválida")
    _asegura(conn)
    cur = conn.execute("INSERT INTO informes_programados (tipo, filtros, frecuencia, hora, dia, activo) VALUES (?,?,?,?,?,?)",
                       (datos.tipo, json.dumps(datos.filtros, ensure_ascii=False), datos.frecuencia, datos.hora, datos.dia, 1 if datos.activo else 0))
    conn.commit()
    return {"id": int(cur.lastrowid)}


@router.post("/api/informes-programados/{pid}/ejecutar")
def ejecuta_ahora(pid: int, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    from datetime import datetime, timezone
    if user["role"] not in ("admin", "gerente"):
        raise HTTPException(403, "No tienes permiso")
    _asegura(conn)
    fila = conn.execute("SELECT * FROM informes_programados WHERE id=?", (pid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe")
    conn.execute("UPDATE informes_programados SET ultimo=NULL WHERE id=?", (pid,))
    conn.commit()
    creados = ejecutar_programados(conn, datetime.now(timezone.utc).replace(hour=int(fila["hora"][:2]), minute=int(fila["hora"][3:5])))
    return {"ok": True, "borradores": creados}
