"""API de calidad y perfiles: respeta login y sucursal, nunca devuelve pii."""
from fastapi import APIRouter, Depends, HTTPException

from app.auth_routes import branch_scope, get_db, require_login
from app.contracts import load_contracts
from app.eda import profile_table, quality_score

router = APIRouter()


@router.get("/api/quality")
def calidad(user: dict = Depends(require_login), conn=Depends(get_db)):
    alcance = branch_scope(user)
    return {"tablas": {t: quality_score(conn, t, alcance) for t in load_contracts()}}


@router.get("/api/eda/{tabla}")
def perfil(tabla: str, user: dict = Depends(require_login), conn=Depends(get_db)):
    if tabla not in load_contracts():
        raise HTTPException(404, "Tabla desconocida")
    return profile_table(conn, tabla, branch_scope(user))
