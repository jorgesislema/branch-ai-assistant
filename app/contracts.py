"""Contratos de datos: que columnas, tipos y valores acepta cada tabla.

El contrato vive en app/contracts.json (se revisa y se versiona como codigo).
Este modulo lo carga y valida celdas una por una. Cada fallo dice la fila,
la columna, el valor y la razon, igual que se ve en Excel.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

CONTRACTS_PATH = Path(__file__).with_name("contracts.json")

INT_RE = re.compile(r"^-?\d+(\.0+)?$")
NUM_RE = re.compile(r"^-?\d+(\.\d+)?$")
ID_DIGITOS_RE = re.compile(r"^\d+$")
FORMULA_START = ("=", "+", "-", "@")
PHONE_RE = re.compile(r"^\+\d[\d\s-]{6,}$")  # un telefono como +593998765432 no es una formula


@lru_cache(maxsize=1)
def load_contracts() -> dict[str, dict]:
    return json.loads(CONTRACTS_PATH.read_text(encoding="utf-8"))


def norm_header(h: Any) -> str:
    return unicodedata.normalize("NFC", str(h or "")).strip().lower()


def fix_mojibake(s: str) -> str:
    """Arregla texto tipo 'MarÃ­a' (UTF-8 leido como Latin-1). Si no aplica, lo deja igual."""
    if "Ã" in s or "Â" in s:
        try:
            return s.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return s
    return s


def clean_text(v: Any) -> str:
    if v is None:
        return ""
    return unicodedata.normalize("NFC", fix_mojibake(str(v))).strip()


def cast_value(raw: str, ctype: str) -> tuple[Any, str | None]:
    """Convierte un texto al tipo del contrato. Devuelve (valor, error)."""
    if raw == "":
        return None, None
    try:
        if ctype == "id_text":
            # Texto de solo digitos con largo fijo (cedula, RUC). Nunca se
            # convierte a numero: asi no se pierde el cero inicial. El largo
            # se revisa en validate_rows, que conoce el contrato.
            if not ID_DIGITOS_RE.match(raw):
                return None, "debe tener solo digitos"
            return raw, None
        if ctype == "integer":
            if not INT_RE.match(raw):
                return None, "no es un numero entero"
            return int(float(raw)), None
        if ctype == "number":
            if not NUM_RE.match(raw):
                return None, "no es un numero (use punto decimal)"
            return float(raw), None
        if ctype == "date":
            return datetime.strptime(raw[:10], "%Y-%m-%d").strftime("%Y-%m-%d"), None
        if ctype == "datetime":
            r = raw.replace("T", " ")
            for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
                try:
                    return datetime.strptime(r, fmt).strftime("%Y-%m-%d %H:%M"), None
                except ValueError:
                    continue
            return None, "fecha y hora invalida (formato AAAA-MM-DD HH:MM)"
        if ctype == "time":
            for fmt in ("%H:%M", "%H:%M:%S"):
                try:
                    return datetime.strptime(raw, fmt).strftime("%H:%M"), None
                except ValueError:
                    continue
            return None, "hora invalida (formato HH:MM)"
    except ValueError:
        return None, {"date": "fecha invalida (formato AAAA-MM-DD)"}.get(ctype, "valor invalido")
    return raw, None


def issue(row: int, column: str, value: Any, code: str, message: str, level: str = "error") -> dict:
    return {"row": row, "column": column, "value": value, "code": code, "message": message, "level": level}


# Reglas de negocio entre columnas: la logica vive aqui, los textos y la tolerancia en app/rules/business_rules.json.
def _close(a: float | None, b: float | None, tol: float = 0.011) -> bool:
    return a is None or b is None or abs(a - b) <= tol


BUSINESS_RULES_PATH = Path(__file__).with_name("rules") / "business_rules.json"


@lru_cache(maxsize=1)
def _business_rules() -> dict:
    return json.loads(BUSINESS_RULES_PATH.read_text(encoding="utf-8"))


def _tol() -> float:
    try:
        return float(_business_rules().get("tolerancia", 0.011))
    except (ValueError, TypeError):
        return 0.011


def _duracion_horas(inicio: str | None, fin: str | None) -> float | None:
    """Duracion en horas entre dos YYYY-MM-DD HH:MM. None si falta o es invalida."""
    if not inicio or not fin:
        return None
    try:
        a = datetime.strptime(inicio, "%Y-%m-%d %H:%M")
        b = datetime.strptime(fin, "%Y-%m-%d %H:%M")
        return (b - a).total_seconds() / 3600
    except ValueError:
        return None


def _dias_entre(inicio: str | None, fin: str | None) -> int | None:
    if not inicio or not fin:
        return None
    try:
        a = datetime.strptime(inicio[:10], "%Y-%m-%d").date()
        b = datetime.strptime(fin[:10], "%Y-%m-%d").date()
        return (b - a).days
    except ValueError:
        return None


RULES: list[tuple[str, str, Any]] = [
    ("facturacion_clientes", "subtotal = cantidad x precio_unitario",
     lambda r: _close(r["subtotal"], (r["cantidad"] or 0) * (r["precio_unitario"] or 0), _tol())),
    ("facturacion_clientes", "total = subtotal + iva",
     lambda r: _close(r["total"], (r["subtotal"] or 0) + (r["iva"] or 0), _tol())),
    ("facturacion_clientes", "iva = subtotal x iva_porcentaje / 100",
     lambda r: r["subtotal"] is None or r["iva_porcentaje"] is None or r["iva"] is None or _close(
         r["iva"], (r["subtotal"] or 0) * r["iva_porcentaje"] / 100, _tol())),
    ("compras_insumos", "monto_total = cantidad x precio_unitario",
     lambda r: _close(r["monto_total"], (r["cantidad"] or 0) * (r["precio_unitario"] or 0), _tol())),
    ("servicios_basicos", "monto_total = consumo x tarifa_unitaria (solo m3, kWh y lineas; Mbps y servicio son tarifa fija)",
     lambda r: r["unidad"] not in ("m3", "kWh", "líneas") or _close(r["monto_total"], (r["consumo"] or 0) * (r["tarifa_unitaria"] or 0), _tol())),
    ("eventos_mantenimiento", "costo_total = mano de obra + materiales",
     lambda r: _close(r["costo_total"], (r["costo_mano_obra"] or 0) + (r["costo_materiales"] or 0), _tol())),
    ("eventos_mantenimiento", "fecha_fin no puede ser antes de fecha_inicio",
     lambda r: not (r["fecha_inicio"] and r["fecha_fin"]) or r["fecha_fin"] >= r["fecha_inicio"]),
    ("eventos_mantenimiento", "horas_parado <= duracion del evento",
     lambda r: (lambda d: d is None or (r["horas_parado"] or 0) <= d + 0.01)(_duracion_horas(r["fecha_inicio"], r["fecha_fin"]))),
    ("facturacion_clientes", "dias_cobro = fecha_pago - fecha_emision",
     lambda r: r["fecha_pago"] is None or r["dias_cobro"] is None or _dias_entre(r["fecha_emision"], r["fecha_pago"]) == r["dias_cobro"]),
    ("quejas_reclamos", "dias_resolucion = fecha_resolucion - fecha_reclamo",
     lambda r: r["fecha_resolucion"] is None or r["dias_resolucion"] is None or _dias_entre(r["fecha_reclamo"], r["fecha_resolucion"]) == r["dias_resolucion"]),
    ("facturacion_clientes", "estado Pagada exige fecha_pago",
     lambda r: r["estado"] != "Pagada" or bool(r["fecha_pago"])),
]


IVA_PATH = Path(__file__).with_name("rules") / "iva.json"


@lru_cache(maxsize=1)
def _iva_table() -> list[dict]:
    return json.loads(IVA_PATH.read_text(encoding="utf-8"))["tarifas"]


def _parecido_a(texto: str, opciones: list) -> str | None:
    """Devuelve una opcion existente parecida al texto, o None. Para SIMILAR_VALUE."""
    import difflib

    mejor: str | None = None
    mejor_nota = 0.0
    for op in opciones:
        nota = difflib.SequenceMatcher(None, texto.lower(), str(op).lower()).ratio()
        if nota > mejor_nota:
            mejor_nota = nota
            mejor = str(op)
    if mejor is not None and mejor_nota >= 0.75 and mejor != texto:
        return mejor
    return None


def iva_rate_for(fecha: str | None) -> int | None:
    """Tarifa general del IVA vigente en una fecha AAAA-MM-DD (segun app/rules/iva.json)."""
    if not fecha:
        return None
    for t in _iva_table():
        if t["desde"] <= fecha and (t["hasta"] is None or fecha <= t["hasta"]):
            return t["porcentaje"]
    return None


def _cedula_valida_ec(v: str) -> bool:
    """Digito verificador de cedula ecuatoriana (modulo 10). Solo orienta."""
    if len(v) != 10 or not v.isdigit():
        return False
    if not 1 <= int(v[:2]) <= 24 or int(v[2]) >= 6:
        return False
    total = 0
    for i in range(9):
        p = int(v[i]) * (2 if i % 2 == 0 else 1)
        total += p - 9 if p >= 10 else p
    return (10 - total % 10) % 10 == int(v[9])


def _ruc_valido_ec(v: str) -> bool:
    """Digito verificador de RUC ecuatoriano. Solo orienta."""
    if len(v) != 13 or not v.isdigit() or not v.endswith("001"):
        return False
    tercero = int(v[2])
    if tercero <= 5:
        return _cedula_valida_ec(v[:10])
    if tercero == 6:  # sector publico, modulo 11 sobre 8 digitos
        coef = (3, 2, 7, 6, 5, 4, 3, 2)
        total = sum(int(v[i]) * coef[i] for i in range(8))
        return (11 - total % 11) % 11 == int(v[8])
    if tercero == 9:  # privado, modulo 11 sobre 9 digitos
        coef = (4, 3, 2, 7, 6, 5, 4, 3, 2)
        total = sum(int(v[i]) * coef[i] for i in range(9))
        return (11 - total % 11) % 11 == int(v[9])
    return False


def aviso_id(columna: str, valor: str) -> tuple[str, str] | None:
    """Aviso si el digito verificador no cuadra. Nunca es error: los datos
    de prueba son ficticios y el validador oficial los rechaza."""
    if columna == "cedula":
        if not _cedula_valida_ec(valor):
            return ("CEDULA_INVALIDA", "la cedula no pasa el digito verificador (dato ficticio: solo aviso)")
    elif columna in ("cliente_ruc", "identificacion_fiscal"):
        if not _ruc_valido_ec(valor):
            return ("RUC_INVALIDO", "el RUC no pasa el digito verificador (dato ficticio: solo aviso)")
    return None


def validate_rows(
    table: str,
    rows: list[tuple[int, dict[str, str]]],
    known_ids: dict[str, set],
) -> tuple[list[dict], list[dict], list[dict]]:
    """Valida filas ya normalizadas a texto.

    rows: lista de (numero_de_fila_en_el_archivo, {columna: texto}).
    known_ids: ids ya existentes por tabla (para revisar llaves foraneas).
    Devuelve (filas_limpias, errores, avisos). Una fila limpia es {columna: valor_tipado}.
    """
    contract = load_contracts()[table]
    pk = contract["primary_key"]
    errors: list[dict] = []
    warnings: list[dict] = []
    clean: list[dict] = []
    seen_pk: dict[Any, int] = {}

    for rownum, raw in rows:
        out: dict[str, Any] = {}
        row_ok = True
        for col in contract["columns"]:
            name = col["name"]
            text = clean_text(raw.get(name, ""))
            if text == "":
                if col.get("required"):
                    errors.append(issue(rownum, name, "", "MISSING_REQUIRED", "falta un dato obligatorio"))
                    row_ok = False
                out[name] = None
                continue
            value, err = cast_value(text, col["type"])
            if err:
                errors.append(issue(rownum, name, text, "BAD_TYPE", err))
                row_ok = False
                out[name] = None
                continue
            if col["type"] == "id_text":
                largo = col.get("largo", 0)
                if largo and len(value) != largo:
                    errors.append(issue(rownum, name, text, "BAD_TYPE",
                                        f"debe tener {largo} digitos"))
                    row_ok = False
                    out[name] = None
                    continue
                av = aviso_id(name, value)
                if av:
                    warnings.append(issue(rownum, name, text, av[0], av[1], "warning"))
            if col["type"] == "text" and text.startswith(FORMULA_START) and not NUM_RE.match(text) and not PHONE_RE.match(text):
                warnings.append(issue(rownum, name, text, "FORMULA_LIKE",
                                      "el texto empieza como una formula de Excel; se exporta con proteccion", "warning"))
            if "min" in col and isinstance(value, (int, float)) and value < col["min"]:
                errors.append(issue(rownum, name, text, "OUT_OF_RANGE", f"debe ser mayor o igual a {col['min']}"))
                row_ok = False
            if "allowed" in col and text not in col["allowed"]:
                if _parecido_a(text, col["allowed"]):
                    warnings.append(issue(rownum, name, text, "SIMILAR_VALUE",
                                          f"valor parecido a uno existente: {_parecido_a(text, col['allowed'])}", "warning"))
                else:
                    warnings.append(issue(rownum, name, text, "NEW_CATEGORY",
                                          "valor nuevo, no estaba en los datos de referencia", "warning"))
            ref = col.get("references")
            if ref and value is not None and value not in known_ids.get(ref, set()):
                errors.append(issue(rownum, name, text, "FK_NOT_FOUND", f"no existe en {ref}"))
                row_ok = False
            out[name] = value
        key = out.get(pk)
        if key is not None:
            if key in seen_pk:
                errors.append(issue(rownum, pk, key, "DUPLICATE_PK", f"repetido (ya aparece en la fila {seen_pk[key]})"))
                row_ok = False
            else:
                seen_pk[key] = rownum
        if row_ok and table == "facturacion_clientes":
            expected = iva_rate_for(out.get("fecha_emision"))
            pct = out.get("iva_porcentaje")
            if expected is not None and pct is not None and pct != expected:
                warnings.append(issue(rownum, "iva_porcentaje", pct, "IVA_TARIFA",
                                      f"la tarifa general en {out['fecha_emision']} es {expected}%", "warning"))
        if row_ok:
            for rt, desc, fn in RULES:
                if rt == table and not fn(out):
                    warnings.append(issue(rownum, "(reglas)", "", "RULE_MISMATCH", f"no cumple: {desc}", "warning"))
            clean.append(out)
    return clean, errors, warnings
