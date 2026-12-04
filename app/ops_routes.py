"""Mantenimiento/equipos y personal: listas con permiso por sucursal y enmascarado."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth_routes import branch_scope, get_db, require_login
from app.kpi_routes import datos_al
from app.masking import apply_masking

router = APIRouter()
LICENCIAS = ("Licencia Maternidad", "Permiso", "Reposo Médico", "Vacaciones")


def _ph(scope):
    return ",".join("?" for _ in scope)


@router.get("/api/mantenimiento/proximos")
def proximos(dias: int = Query(90, ge=1, le=365), user: dict = Depends(require_login), conn=Depends(get_db)):
    from app.kpis import _scope as _sc
    try:
        scope = _sc(conn, None, branch_scope(user))
    except PermissionError:
        raise HTTPException(403, "No tienes permiso")
    hoy = date.today().isoformat()
    limite = str(date.fromisoformat(hoy) + timedelta(days=dias))
    filas = conn.execute(
        f"SELECT id_equipo, tipo_equipo, id_sucursal, estado, proximo_mantenimiento FROM inventario_equipos "
        f"WHERE id_sucursal IN ({_ph(scope)}) AND proximo_mantenimiento BETWEEN ? AND ? ORDER BY proximo_mantenimiento",
        scope + [hoy, limite]).fetchall()
    salida = []
    for r in filas:
        try:
            en = (date.fromisoformat(r["proximo_mantenimiento"][:10]) - date.fromisoformat(hoy)).days
        except (ValueError, TypeError):
            continue
        salida.append({"equipo": r["id_equipo"], "tipo": r["tipo_equipo"], "sucursal": r["id_sucursal"],
                       "estado": r["estado"], "fecha": r["proximo_mantenimiento"][:10], "en_dias": en,
                       "banda": "30" if en <= 30 else ("60" if en <= 60 else "90")})
    return {"proximos": salida, "datos_al": datos_al(conn)}


@router.get("/api/equipos/vida")
def vida(user: dict = Depends(require_login), conn=Depends(get_db)):
    from app.kpis import _scope as _sc
    try:
        scope = _sc(conn, None, branch_scope(user))
    except PermissionError:
        raise HTTPException(403, "No tienes permiso")
    hoy = date.today()
    salida = []
    for r in conn.execute(f"SELECT id_equipo, tipo_equipo, id_sucursal, estado, fecha_compra, vida_util_meses FROM inventario_equipos WHERE id_sucursal IN ({_ph(scope)})", scope):
        try:
            fc = date.fromisoformat(r["fecha_compra"][:10])
            edad = (hoy.year - fc.year) * 12 + (hoy.month - fc.month)
        except (ValueError, TypeError):
            continue
        vida_u = r["vida_util_meses"] or 0
        salida.append({"equipo": r["id_equipo"], "tipo": r["tipo_equipo"], "sucursal": r["id_sucursal"],
                       "estado": r["estado"], "edad_meses": edad, "vida_util": vida_u,
                       "restante": vida_u - edad, "vencido": edad > vida_u})
    return {"equipos": salida, "datos_al": datos_al(conn)}


@router.get("/api/personal/distribucion")
def distribucion(user: dict = Depends(require_login), conn=Depends(get_db)):
    from app.kpis import _scope as _sc
    try:
        scope = _sc(conn, None, branch_scope(user))
    except PermissionError:
        raise HTTPException(403, "No tienes permiso")
    por_suc = {r[0]: r[1] for r in conn.execute(f"SELECT id_sucursal, COUNT(*) FROM empleados WHERE id_sucursal IN ({_ph(scope)}) AND estado='Activo' GROUP BY id_sucursal", scope)}
    por_dep = {r[0]: r[1] for r in conn.execute(f"SELECT departamento, COUNT(*) FROM empleados WHERE id_sucursal IN ({_ph(scope)}) AND estado='Activo' GROUP BY departamento", scope)}
    por_cargo = {r[0]: r[1] for r in conn.execute(f"SELECT cargo, COUNT(*) FROM empleados WHERE id_sucursal IN ({_ph(scope)}) AND estado='Activo' GROUP BY cargo", scope)}
    filas = conn.execute(f"SELECT fecha_ingreso FROM empleados WHERE id_sucursal IN ({_ph(scope)}) AND estado='Activo'", scope).fetchall()
    hoy = date.today()
    edades = []
    for (f,) in filas:
        try:
            edades.append((hoy - date.fromisoformat(f[:10])).days / 365.25)
        except (ValueError, TypeError):
            pass
    return {"por_sucursal": por_suc, "por_departamento": por_dep, "por_cargo": por_cargo,
            "antiguedad_promedio_anos": round(sum(edades) / len(edades), 1) if edades else None,
            "datos_al": datos_al(conn)}


@router.get("/api/personal/licencias")
def licencias(desde: str = "2027-01-01", hasta: str = "2027-12-31",
              user: dict = Depends(require_login), conn=Depends(get_db)):
    from app.contracts import load_contracts
    from app.kpis import _scope as _sc
    try:
        scope = _sc(conn, None, branch_scope(user))
    except PermissionError:
        raise HTTPException(403, "No tienes permiso")
    mq = ",".join("?" for _ in LICENCIAS)
    filas = conn.execute(
        f"SELECT a.fecha, a.tipo_jornada, a.estado, e.nombre_completo, e.cedula, e.salario_base, e.id_sucursal "
        f"FROM asistencia_personal a JOIN empleados e ON e.id_empleado=a.id_empleado "
        f"WHERE a.id_sucursal IN ({_ph(scope)}) AND a.fecha BETWEEN ? AND ? AND a.tipo_jornada IN ({mq}) "
        f"ORDER BY a.fecha DESC LIMIT 500", scope + [desde[:10], hasta[:10]] + list(LICENCIAS)).fetchall()
    cols = load_contracts()["empleados"]["columns"]
    recs = [{"fecha": r["fecha"], "tipo": r["tipo_jornada"], "estado": r["estado"], "sucursal": r["id_sucursal"],
             "nombre_completo": r["nombre_completo"], "cedula": r["cedula"], "salario_base": r["salario_base"]} for r in filas]
    return {"licencias": apply_masking(recs, user["role"], cols), "datos_al": datos_al(conn)}


PLAZO = {"Alta": 1, "Media": 2, "Baja": 3}


@router.get("/api/reclamos/abiertos")
def abiertos(user: dict = Depends(require_login), conn=Depends(get_db)):
    """Reclamos en Recibido/En proceso con dias de antiguedad; rojo si pasa la meta por gravedad."""
    from app.kpis import _scope as _sc
    try:
        scope = _sc(conn, None, branch_scope(user))
    except PermissionError:
        raise HTTPException(403, "No tienes permiso")
    hoy = date.today()
    filas = conn.execute(
        f"SELECT id_reclamo, id_sucursal, fecha_reclamo, gravedad, tipo_reclamo, canal_recepcion FROM quejas_reclamos "
        f"WHERE id_sucursal IN ({_ph(scope)}) AND estado IN ('Recibido','En proceso') ORDER BY fecha_reclamo", scope).fetchall()
    salida = []
    for r in filas:
        try:
            dias = (hoy - date.fromisoformat(r["fecha_reclamo"][:10])).days
        except (ValueError, TypeError):
            continue
        meta = PLAZO.get(r["gravedad"], 3)
        salida.append({"reclamo": r["id_reclamo"], "sucursal": r["id_sucursal"], "fecha": r["fecha_reclamo"][:10],
                       "gravedad": r["gravedad"], "tipo": r["tipo_reclamo"], "canal": r["canal_recepcion"],
                       "antiguedad_dias": dias, "meta_dias": meta, "vencido": dias > meta})
    return {"abiertos": salida, "datos_al": datos_al(conn)}
