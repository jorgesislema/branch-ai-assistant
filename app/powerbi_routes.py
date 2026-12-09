"""Exportacion para Power BI: modelo en estrella sin columnas restricted."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.audit import registra
from app.auth_routes import branch_scope, get_db, require_csrf

router = APIRouter()

MSG_SAL = "Configura POWERBI_SALT primero"


class PowerBIIn(BaseModel):
    formato: str = "csv"
    motivo: str = ""


@router.post("/api/export/powerbi")
def exporta_powerbi(datos: PowerBIIn, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    from app import powerbi_export as _px
    from app.config import settings
    if user["role"] not in ("admin", "analista", "gerente"):
        raise HTTPException(403, "No tienes permiso")
    if datos.formato not in ("csv", "xlsx"):
        raise HTTPException(400, "Formato inválido")
    if not settings.powerbi_salt:
        raise HTTPException(400, MSG_SAL)
    if user["role"] == "admin" and not datos.motivo.strip():
        raise HTTPException(400, "El admin indica el motivo por escrito")
    alcance = branch_scope(user)
    scope = None if alcance is None else list(alcance)
    try:
        res = _px.exporta(conn, formato=datos.formato, scope=scope)
    except ValueError as e:
        raise HTTPException(400, str(e))
    detalle = f"formato={datos.formato} tablas={len(res['tablas'])} motivo={datos.motivo.strip()[:120]}"
    haches = ",".join(v["sha256"][:12] for v in res["tablas"].values())
    registra(conn, user["username"], "exporta_powerbi", Path(res["carpeta"]).name,
             (detalle + " sha=" + haches)[:400], "")
    return {"carpeta": res["carpeta"], "formato": datos.formato,
            "archivos": len(res["tablas"]),
            "filas": sum(v["filas"] for v in res["tablas"].values()),
            "prueba": res["manifiesto"]["datos_prueba"],
            "advertencias": res["manifiesto"]["advertencias"]}
