"""API de KPIs con filtro por sucursal y periodo, respeta el permiso del usuario."""
import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth_routes import branch_scope, get_db, require_login
from app.kpis import DEFINICIONES, DEF_POR_ID, desglose, kpi

router = APIRouter()
CATALOGO_PATH = Path(__file__).with_name("kpi_catalog.json")
_CACHE: dict = {}
_VERSION = 0


def bump_kpis() -> None:
    """Invalida la caché de KPIs tras una carga nueva."""
    global _VERSION
    _VERSION += 1
    _CACHE.clear()


def datos_al(conn) -> str:
    """Fecha de la última carga de datos para mostrar en cada panel."""
    try:
        u = conn.execute("SELECT MAX(ts) FROM upload_log WHERE status='ok'").fetchone()[0]
        if u:
            return u[:10]
    except Exception:
        pass
    try:
        f = conn.execute("SELECT MAX(fecha_emision) FROM facturacion_clientes").fetchone()[0]
        return f or ""
    except Exception:
        return ""


def _parse_lista(valor: str | None) -> list[int] | None:
    if not valor:
        return None
    return [int(x) for x in valor.split(",") if x.strip().isdigit()]


@router.get("/api/kpis/definitions")
def definiciones(user: dict = Depends(require_login)):
    from app.kpis import reglas as _reglas
    catalogo = json.loads(CATALOGO_PATH.read_text(encoding="utf-8"))
    hechos = {c for d in DEFINICIONES for c in d["cat"]}
    for k in catalogo["kpis"]:
        k["implementado"] = k["id"] in hechos
    conv = {"alto": "sube", "bajo": "baja", "info": "estable"}
    known = _reglas()
    for d in DEFINICIONES:
        d["mejor_si"] = conv.get(known.get(d["id"], {}).get("mejor"), "estable")
    return {"definiciones": DEFINICIONES, "catalogo": catalogo}


@router.get("/api/kpis")
def lista(ids: str = Query(...), sucursales: str | None = None, desde: str = "2022-01-01",
          hasta: str = "2027-12-31", por: str | None = None,
          user: dict = Depends(require_login), conn=Depends(get_db)):
    from app.kpis import _scope
    permitidas = branch_scope(user)
    pedidas = _parse_lista(sucursales)
    try:
        scope = _scope(conn, pedidas, permitidas)
    except PermissionError:
        raise HTTPException(403, "No tienes permiso")
    nombres = [x.strip() for x in ids.split(",") if x.strip()]
    for n in nombres:
        if n not in DEF_POR_ID:
            raise HTTPException(404, f"KPI desconocido: {n}")
    clave = (_VERSION, tuple(sorted(nombres)), tuple(scope or []), desde, hasta, por or "")
    if clave in _CACHE:
        return _CACHE[clave]
    salida = {}
    for n in nombres:
        r = kpi(conn, n, desde, hasta, scope)
        if por:
            try:
                r["desglose"] = desglose(conn, n, por, desde, hasta, scope)
            except KeyError as e:
                raise HTTPException(400, str(e))
        salida[n] = r
    resp = {"kpis": salida, "sucursales": scope, "desde": desde, "hasta": hasta, "datos_al": datos_al(conn)}
    _CACHE[clave] = resp
    return resp


@router.get("/api/cartera/vencidas")
def vencidas(hasta: str = "2027-12-31", user: dict = Depends(require_login), conn=Depends(get_db)):
    from app.kpis import _scope as _sc
    permitidas = branch_scope(user)
    try:
        scope = _sc(conn, None, permitidas)
    except PermissionError:
        raise HTTPException(403, "No tienes permiso")
    ph = ",".join("?" for _ in scope)
    filas = conn.execute(
        f"SELECT numero_factura, cliente_nombre, id_sucursal, fecha_vencimiento, total FROM facturacion_clientes "
        f"WHERE id_sucursal IN ({ph}) AND fecha_emision<=? AND (estado='Vencida' OR (estado='Pendiente' AND fecha_vencimiento < ?)) "
        f"ORDER BY fecha_vencimiento LIMIT 1000", scope + [hasta[:10], hasta[:10]]).fetchall()
    ref = hasta[:10]
    try:
        from datetime import date as _d
        r0 = _d.fromisoformat(ref)
    except ValueError:
        from datetime import date as _d2
        r0 = _d2.today()
    salida = []
    for r in filas:
        try:
            from datetime import date as _d3
            mora = max(0, (r0 - _d3.fromisoformat(r["fecha_vencimiento"][:10])).days)
        except (ValueError, TypeError):
            mora = 0
        salida.append({"factura": r["numero_factura"], "cliente": r["cliente_nombre"], "sucursal": r["id_sucursal"],
                       "vence": r["fecha_vencimiento"], "dias_mora": mora, "total": r["total"]})
    return {"vencidas": salida, "datos_al": datos_al(conn)}


@router.get("/api/presupuesto/comparacion")
def compara_presupuesto(desde: str = "2027-01-01", hasta: str = "2027-12-31",
                        user: dict = Depends(require_login), conn=Depends(get_db)):
    from app.kpis import _scope as _sc
    from app.kpis import foto as _foto, medidas as _med
    permitidas = branch_scope(user)
    try:
        scope = _sc(conn, None, permitidas)
    except PermissionError:
        raise HTTPException(403, "No tienes permiso")
    try:
        pres = conn.execute("SELECT id_sucursal, substr(mes,1,7) AS m, rubro, SUM(monto) FROM presupuesto_mensual GROUP BY id_sucursal, m, rubro").fetchall()
    except Exception:
        pres = []
    if not pres:
        return {"tiene_presupuesto": False, "filas": [], "datos_al": datos_al(conn)}
    meses = sorted({r[1] for r in pres})
    base = _med(conn, meses, scope)
    fref = _foto(conn, hasta[:10], scope)
    reales = {"servicios_basicos": {m: base[m]["sb"] for m in meses},
              "mantenimiento": {m: base[m]["ev_costo"] for m in meses},
              "insumos": {m: base[m]["com_monto"] for m in meses},
              "nomina": {m: fref["nomina"] for m in meses},
              "compensaciones": {m: base[m]["comp"] for m in meses}}
    plan: dict[tuple, float] = {}
    for s, m, rubro, monto in pres:
        if s in scope:
            plan[(m, rubro)] = plan.get((m, rubro), 0.0) + (monto or 0)
    filas = []
    for (m, rubro), p in sorted(plan.items()):
        if m < desde[:7] or m > hasta[:7]:
            continue
        r = reales.get(rubro, {}).get(m, 0.0)
        desv = round(100 * (r - p) / p, 1) if p else (None if not r else 100.0)
        estado = "verde" if desv is not None and abs(desv) <= 5 else ("amarillo" if desv is not None and abs(desv) <= 15 else "rojo")
        filas.append({"mes": m, "rubro": rubro, "real": round(r, 2), "presupuesto": round(p, 2),
                      "desvio_pct": desv, "estado": estado})
    return {"tiene_presupuesto": True, "filas": filas, "datos_al": datos_al(conn)}
