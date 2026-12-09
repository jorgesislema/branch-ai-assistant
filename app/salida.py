"""Salida segura: filtro por sucursal, enmascarado y bitacora con motivo.

Toda respuesta que devuelva filas de tablas de negocio pasa por aqui:
(a) solo filas de las sucursales del usuario; (b) columnas restricted
enmascaradas segun el rol; (c) si un auditor ve datos sin ocultar con
motivo, el motivo queda en la bitacora. Solo admin ve todo sin motivo.
"""
from __future__ import annotations

from app.audit import registra
from app.auth_routes import branch_scope
from app.contracts import load_contracts
from app.masking import apply_masking, mask_value

# Claves de filas de detalle que son dato restringido aunque no tengan el
# nombre exacto de la columna (las usa el auditor en sus hallazgos).
CLAVES_RESTRINGIDAS = {"cedula", "cliente_ruc", "rucs", "salario", "salario_base",
                        "email", "telefono", "whatsapp", "cliente_contacto",
                        "nombre_completo", "justificacion"}


def _columnas(tabla: str) -> list[dict]:
    try:
        spec = load_contracts().get(tabla) or {}
    except Exception:
        return []
    return spec.get("columns", [])


def filas_seguras(conn, user: dict, tabla: str, filas: list | None,
                  motivo: str | None = None, col_suc: str = "id_sucursal") -> list[dict]:
    """Filtra por sucursal y enmascara restricted. Devuelve filas nuevas."""
    filas = [dict(r) for r in (filas or [])]
    cols = _columnas(tabla)
    if scope := branch_scope(user):
        if any(c["name"] == col_suc for c in cols):
            filas = [r for r in filas if r.get(col_suc) in scope]
    restr = {c["name"] for c in cols if c.get("classification") == "restricted"}
    if not restr or not filas:
        return filas
    if user["role"] == "admin" or (user["role"] == "auditor" and motivo):
        if motivo:
            registra(conn, user["username"], "acceso_restringido", tabla,
                     f"motivo={motivo}", "")
        return filas
    return apply_masking(filas, user["role"], cols)


# Clave de fila de detalle -> (tabla, columna id) para saber la sucursal.
ID_SUCURSAL_POR_ID = {
    "id_factura": ("facturacion_clientes", "id_factura"),
    "id_compra": ("compras_insumos", "id_compra"),
    "id_evento": ("eventos_mantenimiento", "id_evento"),
    "evento": ("eventos_mantenimiento", "id_evento"),
    "id_reclamo": ("quejas_reclamos", "id_reclamo"),
    "reclamo": ("quejas_reclamos", "id_reclamo"),
    "id_equipo": ("inventario_equipos", "id_equipo"),
    "id_asistencia": ("asistencia_personal", "id_asistencia"),
    "id_empleado": ("empleados", "id_empleado"),
    "empleado": ("empleados", "id_empleado"),
}


def _ids_multiples(valor) -> list:
    if isinstance(valor, str) and "," in valor:
        return [v.strip() for v in valor.split(",") if v.strip()]
    return [valor]


def _identificadores(tabla: str, colid: str) -> tuple[str, str]:
    """Valida tabla y columna contra el contrato antes de usarlos en SQL.
    Los identificadores nunca vienen del usuario: salen de esta tabla fija
    y se comprueban aqui (ver tests/test_auth.py::test_sin_sql_concatenado)."""
    try:
        cols = {c["name"] for c in load_contracts()[tabla]["columns"]}
    except KeyError:
        raise ValueError(f"tabla desconocida: {tabla}")
    if colid not in cols or "id_sucursal" not in cols:
        raise ValueError(f"columna desconocida: {tabla}.{colid}")
    return tabla, colid


def sucursales_de_fila(conn, fila: dict) -> set | None:
    """Sucursales atribuibles a una fila de detalle. None = sin dato."""
    out: set = set()
    for clave, (tabla, colid) in ID_SUCURSAL_POR_ID.items():
        if clave in fila and fila[clave] not in (None, ""):
            tabla, colid = _identificadores(tabla, colid)
            for v in _ids_multiples(fila[clave]):
                try:
                    r = conn.execute(f'SELECT id_sucursal FROM "{tabla}" WHERE "{colid}"=?', (v,)).fetchone()
                except Exception:
                    continue
                if r and r[0] is not None:
                    try:
                        out.add(int(r[0]))
                    except (ValueError, TypeError):
                        pass
    if "usuario" in fila and fila["usuario"]:
        try:
            r = conn.execute("SELECT sucursal_id FROM users WHERE username=?", (fila["usuario"],)).fetchone()
        except Exception:
            r = None
        if r and r[0] is not None:
            try:
                out.add(int(r[0]))
            except (ValueError, TypeError):
                pass
    return out or None


def _enmascara_detalle(filas: list[dict], rol: str) -> list[dict]:
    if rol == "admin":
        return [dict(r) for r in filas]
    salida = []
    for r in filas:
        copia = dict(r)
        for k in CLAVES_RESTRINGIDAS:
            if k in copia and copia[k] not in (None, ""):
                copia[k] = mask_value(k, copia[k], rol)
        salida.append(copia)
    return salida


def hallazgos_para(conn, user: dict, hallazgos: list[dict], motivo: str | None = None) -> list[dict]:
    """Hallazgos y filas de detalle para el rol. El gerente solo ve lo de
    sus sucursales (o reglas globales sin dato de sucursal). El auditor con
    motivo ve los datos completos y queda en bitacora."""
    if user["role"] == "admin":
        return hallazgos
    completo = user["role"] == "auditor" and bool(motivo)
    if completo:
        registra(conn, user["username"], "acceso_restringido", "auditoria/hallazgos",
                 f"motivo={motivo}", "")
    scope = branch_scope(user)
    if scope is None:
        if completo:
            return hallazgos
        return [{**h, "filas": _enmascara_detalle(h.get("filas", []), user["role"])}
                for h in hallazgos]
    adentro = set(scope)
    salida = []
    for h in hallazgos:
        filas = []
        vistos: set = set()
        con_dato = False
        for f in h.get("filas", []):
            sucs = sucursales_de_fila(conn, f)
            if sucs is None:
                filas.append(f)
                continue
            con_dato = True
            if sucs & adentro:
                vistos |= sucs & adentro
                filas.append(f)
        if con_dato and not vistos and h.get("filas"):
            continue
        copia = dict(h)
        copia["filas"] = filas if completo else _enmascara_detalle(filas, user["role"])
        salida.append(copia)
    return salida
