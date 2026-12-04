"""Gobierno de datos: catalogo, linaje, revision de accesos y retencion."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from app.auth_routes import get_db, require_csrf, require_login, require_role
from app.contracts import load_contracts

router = APIRouter()
GOV_PATH = Path(__file__).with_name("data_governance.json")
ORDEN = {"restricted": 3, "confidential": 2, "internal": 1, "public": 0}


@lru_cache(maxsize=1)
def gobierno() -> dict:
    return json.loads(GOV_PATH.read_text(encoding="utf-8"))


def version_contratos() -> str:
    from app.contracts import CONTRACTS_PATH
    return hashlib.sha256(CONTRACTS_PATH.read_bytes()).hexdigest()[:12]


@router.get("/api/catalog")
def catalogo(user: dict = Depends(require_login), conn=Depends(get_db)):
    contratos = load_contracts()
    gov = gobierno()["tablas"]
    tablas = []
    for t, c in contratos.items():
        g = gov.get(t, {})
        cols = [{"nombre": x["name"], "tipo": x["type"], "clasificacion": x.get("classification", "internal"),
                 "pii": bool(x.get("pii")), "requerida": bool(x.get("required"))} for x in c["columns"]]
        maxima = max((x["clasificacion"] for x in cols), key=lambda k: ORDEN.get(k, 0))
        try:
            ult = conn.execute("SELECT ts, username FROM upload_log WHERE table_name=? ORDER BY id DESC LIMIT 1", (t,)).fetchone()
        except Exception:
            ult = None
        tablas.append({"tabla": t, "dueno": g.get("dueno", "admin"), "proposito": g.get("proposito", ""),
                       "retencion_dias": g.get("retencion_dias", 730), "fuente": g.get("fuente", ""),
                       "max_clasificacion": maxima, "columnas": cols,
                       "ultima_carga": ult["ts"] if ult else None, "quien_subio": ult["username"] if ult else None,
                       "version_contratos": version_contratos()})
    return {"tablas": tablas}


@router.get("/api/lineage/{tabla}")
def linaje(tabla: str, user: dict = Depends(require_login), conn=Depends(get_db)):
    if tabla not in load_contracts():
        raise HTTPException(404, "Tabla desconocida")
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(upload_log)").fetchall()}
        rep = ", repaired" if "repaired" in cols else ", 0 AS repaired"
        filas = conn.execute(f"SELECT ts AS fecha, filename AS archivo, sha256, username AS usuario, rows_loaded AS filas, mode AS modo, is_test{rep} FROM upload_log WHERE table_name=? ORDER BY id", (tabla,)).fetchall()
    except Exception:
        filas = []
    cargas = [{"archivo": r["archivo"], "sha256": r["sha256"], "usuario": r["usuario"], "fecha": r["fecha"],
               "filas": r["filas"], "modo": r["modo"], "es_prueba": bool(r["is_test"])} for r in filas]
    reparaciones = [{"fecha": r["fecha"], "reparadas": r["repaired"]} for r in filas if r["repaired"]]
    return {"tabla": tabla, "cargas": cargas, "reparaciones": reparaciones}


@router.get("/api/governance/access-review")
def revision_accesos(user: dict = Depends(require_role("admin", "auditor")), conn=Depends(get_db)):
    hoy = datetime.now(timezone.utc)
    salida = []
    for r in conn.execute("SELECT username, role, sucursal_id, active, last_login FROM users ORDER BY username"):
        dias = None
        if r["last_login"]:
            try:
                f = datetime.fromisoformat(r["last_login"])
                if f.tzinfo is None:
                    f = f.replace(tzinfo=timezone.utc)
                dias = (hoy - f).days
            except (ValueError, TypeError):
                dias = None
        salida.append({"usuario": r["username"], "rol": r["role"], "sucursal_id": r["sucursal_id"],
                       "activo": bool(r["active"]), "ultimo_ingreso": r["last_login"],
                       "inactivo_90d": dias is None or dias > 90})
    return {"usuarios": salida}


@router.get("/api/governance/retention")
def estado_retencion(user: dict = Depends(require_role("admin", "auditor")), conn=Depends(get_db)):
    from tools.retention import pendientes
    return {"pendientes": pendientes(conn)}


@router.get("/api/ia/gobierno")
def gobierno_ia(user: dict = Depends(require_role("admin", "auditor")), conn=Depends(get_db)):
    from app.ai_gateway import CONTROLES, modelos_registrados
    from app.config import settings as _s
    try:
        por_usuario = [dict(r) for r in conn.execute(
            "SELECT username, substr(ts,1,10) AS dia, COUNT(*) AS llamadas, SUM(masked_items) AS ocultos FROM ai_usage_log GROUP BY username, dia ORDER BY dia DESC, username LIMIT 100")]
    except Exception:
        por_usuario = []
    try:
        ultimas = [dict(r) for r in conn.execute(
            "SELECT ts, username, purpose, model, input_chars, output_chars, masked_items, status FROM ai_usage_log ORDER BY ts DESC LIMIT 20")]
    except Exception:
        ultimas = []
    return {"enabled": _s.ai_enabled, "modelo": _s.ai_model if _s.ai_enabled else "",
            "modelos_registrados": modelos_registrados(), "controles": CONTROLES,
            "uso_por_usuario_dia": por_usuario, "ultimas_llamadas": ultimas}
