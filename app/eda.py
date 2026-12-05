"""Perfil de datos (EDA) y nota de calidad por tabla.

Completitud: campos obligatorios llenos.
Validez: filas que pasan el contrato de celdas.
Unicidad: claves primarias sin repetir.
Actualidad: dias desde la ultima fecha de la tabla.
Las reglas de negocio incumplidas restan puntos (1 por aviso, tope 15).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from app.contracts import load_contracts
from app.contracts import validate_rows as valida_filas

HOY = date.today


def _filtro_sucursal(tabla: str, sucursales: list[int] | None) -> tuple[str, list]:
    contratos = load_contracts()
    cols = [c["name"] for c in contratos[tabla]["columns"]]
    if sucursales is not None and "id_sucursal" in cols:
        return f'"id_sucursal" IN ({",".join("?" for _ in sucursales)})', list(sucursales)
    return "1=1", []


def _mediana(vals: list[float]) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    n = len(s)
    return float(s[n // 2]) if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def profile_table(conn: sqlite3.Connection, tabla: str, sucursales: list[int] | None = None) -> dict:
    """Perfil por columna. En columnas pii solo conteos, nunca valores."""
    contratos = load_contracts()
    if tabla not in contratos:
        raise KeyError(f"tabla desconocida: {tabla}")
    cols = contratos[tabla]["columns"]
    where, params = _filtro_sucursal(tabla, sucursales)
    total = conn.execute(f'SELECT COUNT(*) FROM "{tabla}" WHERE {where}', params).fetchone()[0]
    columnas = []
    for c in cols:
        nombre, tipo = c["name"], c["type"]
        pii = bool(c.get("pii"))
        n_no_nulo = conn.execute(f'SELECT COUNT("{nombre}") FROM "{tabla}" WHERE {where} AND "{nombre}" IS NOT NULL', params).fetchone()[0]
        distintos = conn.execute(f'SELECT COUNT(DISTINCT "{nombre}") FROM "{tabla}" WHERE {where}', params).fetchone()[0]
        info: dict = {"nombre": nombre, "tipo": tipo, "pii": pii, "nulos": total - n_no_nulo,
                      "nulos_pct": round(100 * (total - n_no_nulo) / total, 1) if total else 0.0,
                      "unicos": distintos, "clasificacion": c.get("classification", "internal")}
        if tipo in ("integer", "number") and not pii and c.get("classification") != "restricted":
            fila = conn.execute(f'SELECT MIN("{nombre}"), MAX("{nombre}"), AVG("{nombre}") FROM "{tabla}" WHERE {where} AND "{nombre}" IS NOT NULL', params).fetchone()
            vals = [float(r[0]) for r in conn.execute(f'SELECT "{nombre}" FROM "{tabla}" WHERE {where} AND "{nombre}" IS NOT NULL', params) if r[0] is not None]
            vals.sort()
            atipicos: list = []
            if len(vals) >= 4:
                q1 = vals[len(vals) // 4]
                q3 = vals[3 * len(vals) // 4]
                iqr = q3 - q1
                lim_bajo, lim_alto = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                atipicos = [v for v in vals if v < lim_bajo or v > lim_alto][:20]
            info.update({"min": fila[0], "max": fila[1], "media": round(fila[2], 2) if fila[2] is not None else None,
                         "mediana": _mediana(vals), "atipicos": atipicos})
        elif tipo in ("date", "datetime", "time"):
            fila = conn.execute(f'SELECT MIN("{nombre}"), MAX("{nombre}") FROM "{tabla}" WHERE {where} AND "{nombre}" IS NOT NULL', params).fetchone()
            info.update({"min": fila[0], "max": fila[1]})
        elif not pii:
            top = conn.execute(f'SELECT "{nombre}", COUNT(*) AS n FROM "{tabla}" WHERE {where} AND "{nombre}" IS NOT NULL GROUP BY "{nombre}" ORDER BY n DESC LIMIT 5', params).fetchall()
            info.update({"top": [{"valor": r[0], "n": r[1]} for r in top]})
        columnas.append(info)
    return {"tabla": tabla, "filas": total, "columnas": columnas}


def _a_texto(fila: sqlite3.Row) -> dict[str, str]:
    return {k: ("" if fila[k] is None else str(fila[k])) for k in fila.keys()}


def quality_score(conn: sqlite3.Connection, tabla: str, sucursales: list[int] | None = None, hoy: date | None = None) -> dict:
    """Nota 0-100 con sus 4 partes visibles y la penalizacion por reglas."""
    contratos = load_contracts()
    if tabla not in contratos:
        raise KeyError(f"tabla desconocida: {tabla}")
    hoy = hoy or HOY()
    cols = contratos[tabla]["columns"]
    where, params = _filtro_sucursal(tabla, sucursales)
    filas = conn.execute(f'SELECT * FROM "{tabla}" WHERE {where}', params).fetchall()
    total = len(filas)
    if total == 0:
        return {"tabla": tabla, "nota": 0, "partes": {"completitud": 0, "validez": 0, "unicidad": 0, "actualidad": 0},
                "penalizacion_reglas": 0, "problemas": ["sin datos para este filtro"]}
    obligatorias = [c["name"] for c in cols if c.get("required")]
    if obligatorias:
        llenas = sum(1 for r in filas for c in obligatorias if r[c] is not None)
        completitud = round(100 * llenas / (total * len(obligatorias)), 1)
    else:
        completitud = 100.0
    ids: dict[str, set] = {t: set() for t in contratos}
    for t in contratos:
        pk = contratos[t]["primary_key"]
        try:
            for (v,) in conn.execute(f'SELECT "{pk}" FROM "{t}"'):
                if v is not None:
                    ids[t].add(v)
        except Exception:
            pass
    texto = [(i + 2, _a_texto(r)) for i, r in enumerate(filas)]
    _, errores, avisos = valida_filas(tabla, texto, ids)
    filas_malas = {e["row"] for e in errores}
    validez = round(100 * (total - len(filas_malas)) / total, 1)
    pk = contratos[tabla]["primary_key"]
    vistos: set = set()
    repetidas = 0
    for r in filas:
        if r[pk] in vistos:
            repetidas += 1
        vistos.add(r[pk])
    unicidad = round(100 * (total - repetidas) / total, 1)
    fechas = [c["name"] for c in cols if c["type"] in ("date", "datetime")]
    ultima: str | None = None
    for c in fechas:
        m = conn.execute(f'SELECT MAX("{c}") FROM "{tabla}" WHERE {where} AND "{c}" IS NOT NULL', params).fetchone()[0]
        if m and (ultima is None or str(m) > ultima):
            ultima = str(m)
    if ultima:
        try:
            dias = (hoy - date.fromisoformat(ultima[:10])).days
        except ValueError:
            dias = 10 ** 6
        actualidad = 100.0 if dias <= 7 else 85.0 if dias <= 30 else 60.0 if dias <= 90 else 30.0 if dias <= 180 else 10.0
    else:
        dias = None
        actualidad = 100.0
    n_reglas = sum(1 for a in avisos if a["code"] == "RULE_MISMATCH")
    penal = min(15, n_reglas)
    nota = round(max(0.0, (completitud + validez + unicidad + actualidad) / 4 - penal), 1)
    problemas = []
    if filas_malas:
        problemas.append(f"{len(filas_malas)} filas con errores de contrato")
    if n_reglas:
        problemas.append(f"{n_reglas} avisos de reglas de negocio")
    if repetidas:
        problemas.append(f"{repetidas} claves repetidas")
    if dias is not None and dias > 90:
        problemas.append(f"ultima fecha hace {dias} dias")
    return {"tabla": tabla, "filas": total, "nota": nota,
            "partes": {"completitud": completitud, "validez": validez, "unicidad": unicidad, "actualidad": actualidad},
            "penalizacion_reglas": penal, "ultima_fecha": ultima, "problemas": problemas}
