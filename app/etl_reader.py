"""Lector de CSV y Excel con deteccion de tabla y reparaciones con aviso.

Lee .csv (utf-8, utf-8-sig; coma o punto y coma) y .xlsx.
Detecta la tabla comparando titulos con los contratos (sin importar
orden ni mayusculas). Repara filas con columnas de mas y avisa.
No valida tipos: eso lo hace contracts.validate_rows.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from .contracts import issue, load_contracts, norm_header


def _contract_headers(table: str) -> list[str]:
    return [c["name"] for c in load_contracts()[table]["columns"]]


def detect_table(headers: list[str]) -> tuple[str | None, list[str]]:
    """Elige la tabla con mas columnas coincidentes. Exige 90% de sus columnas."""
    dados = {norm_header(h) for h in headers}
    mejor: str | None = None
    mejor_nota = 0.0
    for tabla, contrato in load_contracts().items():
        cols = [norm_header(c["name"]) for c in contrato["columns"]]
        if not cols:
            continue
        nota = sum(1 for c in cols if c in dados) / len(cols)
        if nota > mejor_nota:
            mejor_nota = nota
            mejor = tabla
    if mejor is None or mejor_nota < 0.9:
        return None, []
    faltan = [c["name"] for c in load_contracts()[mejor]["columns"] if norm_header(c["name"]) not in dados]
    return mejor, faltan


def _map_headers(headers: list[str], table: str) -> dict[int, str]:
    """Posicion del archivo -> nombre de columna del contrato."""
    por_nombre = {norm_header(c["name"]): c["name"] for c in load_contracts()[table]["columns"]}
    return {i: por_nombre[norm_header(h)] for i, h in enumerate(headers) if norm_header(h) in por_nombre}


def _largos_id(table: str) -> dict[str, int]:
    """Columna id_text -> largo fijo del documento."""
    return {c["name"]: int(c.get("largo", 0)) for c in load_contracts()[table]["columns"]
            if c["type"] == "id_text" and c.get("largo")}


def _completa_ceros(fila: dict[str, str], largos: dict[str, int], num: int) -> list[dict]:
    """Si una celda de documento llega como numero (Excel quito el cero),
    la completa con ceros a la izquierda. Devuelve avisos REPAIRED."""
    avisos = []
    for col, largo in largos.items():
        v = (fila.get(col) or "").strip()
        if not v:
            continue
        m = re.fullmatch(r"(\d+)(?:\.0+)?", v)
        if m and len(m.group(1)) < largo:
            fila[col] = m.group(1).zfill(largo)
            avisos.append(issue(num, col, v, "REPAIRED",
                                f"se completo con ceros a la izquierda hasta {largo} digitos", "warning"))
    return avisos


def _excel_texto(valor: Any) -> str:
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "1" if valor else "0"
    if isinstance(valor, datetime):
        if valor.hour == 0 and valor.minute == 0 and valor.second == 0:
            return valor.strftime("%Y-%m-%d")
        return valor.strftime("%Y-%m-%d %H:%M")
    if isinstance(valor, (int, float)):
        if isinstance(valor, float) and valor.is_integer():
            return str(int(valor))
        return str(valor)
    return str(valor).strip()


def _leer_csv(contenido: bytes) -> list[list[str]]:
    texto = None
    for cod in ("utf-8-sig", "utf-8"):
        try:
            texto = contenido.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    if texto is None:
        texto = contenido.decode("utf-8", errors="replace")
    lineas = texto.splitlines()
    if not lineas:
        return []
    primera = lineas[0]
    delim = ";" if primera.count(";") > primera.count(",") else ","
    return list(csv.reader(io.StringIO(texto), delimiter=delim))


def _leer_xlsx(contenido: bytes) -> list[list[str]] | None:
    """Lista de filas en texto. None si no es un xlsx valido."""
    if not zipfile.is_zipfile(io.BytesIO(contenido)):
        return None
    try:
        import openpyxl
    except ImportError:
        return None
    try:
        libro = openpyxl.load_workbook(io.BytesIO(contenido), data_only=False, read_only=True)
    except Exception:
        return None
    hoja = libro.active
    filas: list[list[str]] = []
    for fila in hoja.iter_rows(values_only=False):
        celdas = list(fila)
        while celdas and (celdas[-1].value is None or str(celdas[-1].value).strip() == ""):
            celdas.pop()
        if not celdas:
            continue
        textos: list[str] = []
        for c in celdas:
            v = c.value
            if c.data_type == "f":
                v = f"={c.value}" if not str(c.value).startswith("=") else str(c.value)
            textos.append(_excel_texto(v))
        if any(t != "" for t in textos):
            filas.append(textos)
    return filas


def _reparar(tabla: str, headers: list[str], fila: list[str], num: int) -> tuple[list[str] | None, dict | None]:
    """Intenta cuadrar una fila larga. Devuelve (fila_arreglada, aviso REPAIRED o None)."""
    contrato = load_contracts()[tabla]
    exceso = len(fila) - len(headers)
    if exceso <= 0:
        return fila, None
    overflow = contrato.get("overflow_column")
    if overflow and overflow in headers:
        pos = headers.index(overflow)
        unida = ",".join(fila[pos:pos + exceso + 1])
        nueva = fila[:pos] + [unida] + fila[pos + exceso + 1:]
        if len(nueva) == len(headers):
            return nueva, issue(num, overflow, unida, "REPAIRED", "columnas de mas unidas en esta columna", "warning")
    vacias = [i for i, v in enumerate(fila) if v == ""]
    if len(vacias) >= exceso:
        nueva = list(fila)
        for _ in range(exceso):
            # quita la vacia mas cercana al final para no mover las primeras columnas
            idx = max(i for i, v in enumerate(nueva) if v == "")
            del nueva[idx]
        if len(nueva) == len(headers):
            return nueva, issue(num, headers[-1], "", "REPAIRED", "celda vacia de mas retirada", "warning")
    return None, None


def read_upload(filename: str, content: bytes, table: str | None = None) -> tuple[str | None, list, list, list]:
    """Lee un archivo subido.

    Devuelve (tabla, filas, errores_archivo, avisos_reparacion).
    filas: lista de (numero_de_fila_estilo_excel, {columna: texto}).
    errores_archivo: NOT_A_SPREADSHEET, UNKNOWN_TABLE o MISSING_COLUMN.
    """
    suf = Path(filename or "").suffix.lower()
    errores: list[dict] = []
    avisos: list[dict] = []
    filas_crudas: list[list[str]] | None = None
    if suf == ".csv":
        filas_crudas = _leer_csv(content)
    elif suf == ".xlsx":
        filas_crudas = _leer_xlsx(content)
        if filas_crudas is None:
            errores.append(issue(0, "", Path(filename).name, "NOT_A_SPREADSHEET", "no es un Excel valido", "error"))
            return table, [], errores, avisos
    else:
        errores.append(issue(0, "", Path(filename).name, "NOT_A_SPREADSHEET", "solo se aceptan .csv y .xlsx", "error"))
        return table, [], errores, avisos
    if not filas_crudas:
        errores.append(issue(0, "", "", "UNKNOWN_TABLE", "archivo vacio o sin titulos", "error"))
        return table, [], errores, avisos
    headers = [h.strip() for h in filas_crudas[0]]
    detectada, faltan_detect = detect_table(headers) if table is None else (table, [])
    if detectada is None:
        errores.append(issue(0, "", "", "UNKNOWN_TABLE", "ninguna tabla coincide con los titulos", "error"))
        # informa la columna que mas falta para orientar (contrato con mejor nota)
        return None, [], errores, avisos
    if table is not None:
        faltan = [c["name"] for c in load_contracts()[detectada]["columns"] if norm_header(c["name"]) not in {norm_header(h) for h in headers}]
    else:
        faltan = faltan_detect
    for col in faltan:
        errores.append(issue(0, col, "", "MISSING_COLUMN", f"falta la columna {col}", "error"))
    if faltan:
        return detectada, [], errores, avisos
    mapa = _map_headers(headers, detectada)
    largos = _largos_id(detectada)
    filas: list[tuple[int, dict[str, str]]] = []
    for num, cruda in enumerate(filas_crudas[1:], start=2):
        if not any((c or "").strip() != "" for c in cruda):
            continue
        if len(cruda) != len(headers):
            if len(cruda) < len(headers):
                cruda = cruda + [""] * (len(headers) - len(cruda))
            else:
                fija, aviso = _reparar(detectada, headers, cruda, num)
                if fija is None:
                    errores.append(issue(num, "", "", "FILA_DESCARTADA",
                                          f"fila con {len(cruda)} columnas no reparable (se esperaban {len(headers)})",
                                          "error"))
                    continue
                cruda = fija
                if aviso is not None:
                    avisos.append(aviso)
        fila = {mapa[i]: (cruda[i] if i < len(cruda) else "") for i in mapa}
        avisos.extend(_completa_ceros(fila, largos, num))
        filas.append((num, fila))
    return detectada, filas, errores, avisos
