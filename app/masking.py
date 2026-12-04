"""Enmascarado de datos restringidos segun el rol.

Regla: restricted (cedula, salario, RUC, telefono, correo, contacto,
nombre de empleado, justificacion) solo lo ve completo el admin.
Los demas roles ven la columna enmascarada, ej. 171*****78.
"""
from __future__ import annotations

from typing import Any


def mask_value(nombre_col: str, valor: Any, rol: str, clasificacion: str = "restricted") -> Any:
    """Enmascara un valor si es restricted y el rol no es admin."""
    if valor is None:
        return None
    if clasificacion != "restricted" or rol == "admin":
        return valor
    texto = str(valor).strip()
    if "@" in texto and "." in texto:
        local, _, dom = texto.partition("@")
        return (local[:2] + "****@" + dom) if len(local) > 2 else ("****@" + dom)
    if len(texto) <= 4:
        return "****"
    return texto[:3] + "*****" + texto[-2:]


def apply_masking(filas: list[dict], rol: str, columnas: list[dict]) -> list[dict]:
    """Aplica la regla a cada fila. No modifica las originales."""
    rest = {c["name"] for c in columnas if c.get("classification") == "restricted"}
    if rol == "admin" or not rest:
        return [dict(r) for r in filas]
    salida = []
    for r in filas:
        copia = dict(r)
        for col in rest:
            if col in copia:
                copia[col] = mask_value(col, copia[col], rol)
        salida.append(copia)
    return salida
