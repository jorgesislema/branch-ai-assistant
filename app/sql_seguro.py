"""Validador de SQL seguro pero útil (Tarea CH3).

Elección: tokenizador propio con la biblioteca estándar (re), sin sqlglot.
Motivo: el SQL permitido es un subconjunto pequeño (un SELECT con JOIN,
WHERE, GROUP BY, HAVING, ORDER BY, LIMIT y una lista cerrada de funciones);
un tokenizador de ~60 líneas basta, no suma dependencia ni licencia nueva y
se audita a simple vista. sqlglot haría lo mismo con 2 MB más y otra licencia.
El filtro de sucursal se construye desde las tablas y alias parseados
(árbol mínimo FROM/JOIN), nunca pegando texto a ciegas: el WHERE original va
entre paréntesis y cada tabla con id_sucursal recibe su propia condición.
"""
from __future__ import annotations

import re

PROHIBIDAS = {"insert", "update", "delete", "drop", "alter", "create", "replace",
              "attach", "detach", "pragma", "vacuum", "union", "intersect", "except"}
TABLAS_SISTEMA = {"users", "sessions", "audit_log", "upload_log", "ai_usage_log",
                  "report_log", "rag_chunks", "rag_fts", "sqlite_master",
                  "sqlite_sequence", "hallazgos", "periodos_cerrados"}
FUNCIONES_OK = {"count", "sum", "avg", "min", "max", "round", "abs", "coalesce",
                "ifnull", "lower", "upper", "trim", "substr", "length",
                "strftime", "date", "case"}
CLAVES_OK = {"select", "distinct", "as", "from", "where", "group", "by", "having",
             "order", "limit", "join", "inner", "left", "right", "full", "outer",
             "cross", "on", "and", "or", "not", "in", "is", "null", "like",
             "between", "case", "when", "then", "else", "end", "asc", "desc",
             "with", "y", "e", "o", "el", "la", "los", "las", "de", "del"}

TOKEN_RE = re.compile(
    r"(?P<str>'(?:[^']|'')*')|(?P<num>\b\d+(?:\.\d+)?\b)|"
    r"(?P<id>\"?[A-Za-z_áéíóúñ][A-Za-z0-9_áéíóúñ]*\"?)|"
    r"(?P<sym><>|!=|>=|<=|\|\||::|[(),.;*=<>+\-/%])|(?P<esp>\s+)",
    re.I)

TABLA_RE = re.compile(
    r"(?i)\bfrom\s+\"?([a-z_]+)\"?(?:\s+(?:as\s+)?\"?([a-z_]+)\"?)?"
    r"|\bjoin\s+\"?([a-z_]+)\"?(?:\s+(?:as\s+)?\"?([a-z_]+)\"?)?")
_ALIAS_NO = {"where", "group", "order", "limit", "having", "join", "inner", "left",
             "right", "full", "outer", "cross", "on", "and", "or", "select"}


def tokens(sql: str) -> list[tuple[str, str]]:
    """Tokeniza sin expresiones sueltas por palabra: strings, números, ids y símbolos."""
    out: list[tuple[str, str]] = []
    for m in TOKEN_RE.finditer(sql):
        if m.group("esp"):
            continue
        if m.group("str"):
            out.append(("str", m.group("str")))
        elif m.group("num"):
            out.append(("num", m.group("num")))
        elif m.group("id"):
            out.append(("id", m.group("id").strip('"')))
        else:
            out.append(("sym", m.group("sym")))
    return out


def _sin_comentarios(sql: str) -> str:
    s = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    s = re.sub(r"(?m)--[^\n]*", " ", s)
    return s.strip()


def tablas_y_alias(sql: str) -> list[tuple[str, str]]:
    """Tablas del FROM y JOIN con su alias (alias = tabla si no hay). Árbol mínimo."""
    s = _sin_comentarios(sql)
    out: list[tuple[str, str]] = []
    for m in TABLA_RE.finditer(s):
        if m.group(1):
            t, a = m.group(1).lower(), (m.group(2) or m.group(1)).lower()
            if a in _ALIAS_NO:
                a = t
            out.append((t, a))
        elif m.group(3):
            t, a = m.group(3).lower(), (m.group(4) or m.group(3)).lower()
            if a in _ALIAS_NO:
                a = t
            if t in ("select", "where", "group", "order", "limit"):
                continue
            out.append((t, a))
    return out


def valida_sql(sql: str, user: dict, contratos: dict) -> tuple[bool, str]:
    """Valida un solo SELECT útil. Devuelve (ok, norma o motivo)."""
    s = _sin_comentarios(sql)
    if s.endswith(";"):
        s = s[:-1].strip()
    if ";" in s:
        return False, "varias sentencias"
    if not re.match(r"(?i)^select\b", s):
        return False, "solo SELECT de una sentencia"
    if len(re.findall(r"(?i)\bselect\b", s)) > 1:
        return False, "subconsultas no permitidas"
    toks = tokens(s)
    bajos = [t[1].lower() if t[0] == "id" else t[1] for t in toks]
    for p in PROHIBIDAS:
        if p in bajos:
            return False, f"prohibido: {p}"
    if "--" in s:
        return False, "prohibido: --"
    tablas = tablas_y_alias(s)
    if not tablas:
        return False, "tabla desconocida"
    if len(tablas) > 3:
        return False, "máximo 3 tablas"
    for t, _a in tablas:
        if t in TABLAS_SISTEMA:
            return False, f"tabla no permitida: {t}"
        if t not in contratos:
            return False, "tabla desconocida"
    # Mapa alias -> tabla y columnas conocidas.
    alias_tabla = {a: t for t, a in tablas}
    todas_cols: dict[str, dict] = {}
    for t, _a in tablas:
        for c in contratos[t]["columns"]:
            todas_cols.setdefault(c["name"].lower(), c)
    for t, a in tablas:
        for c in contratos[t]["columns"]:
            todas_cols.setdefault(f"{a}.{c['name']}".lower(), c)
    # Alias con AS en el SELECT (mes, total...) valen en GROUP BY / ORDER BY / HAVING.
    for m in re.finditer(r"(?i)\bas\s+\"?([a-z_áéíóúñ]+)\"?", s):
        todas_cols.setdefault(m.group(1).lower(), {"name": m.group(1).lower()})
    # * solo dentro de COUNT(*).
    sin_count_star = re.sub(r"(?i)count\s*\(\s*\*\s*\)", "count(1)", s)
    if re.search(r"(?<![\w.])\*(?![\w)])", sin_count_star.replace("(*)", "")) or re.search(r"(?i)^select\s*\*\s*from", s):
        # Permite COUNT(*) ya sustituido; cualquier otro * se rechaza.
        if "*" in sin_count_star:
            return False, "lista las columnas, sin *"
    # Identificadores: deben ser columnas, tablas, alias o palabras permitidas.
    restr = set()
    for t, _a in tablas:
        for c in contratos[t]["columns"]:
            if c.get("classification") == "restricted":
                restr.add(c["name"].lower())
    cols_validas = set(todas_cols)
    tablas_validas = {t for t, _a in tablas} | set(alias_tabla) | {"sqlite_master"}
    i = 0
    while i < len(toks):
        kind, val = toks[i]
        if kind != "id":
            i += 1
            continue
        v = val.lower()
        # nombre.tabla.columna o alias.columna: el último tramo manda.
        if v in FUNCIONES_OK or v in CLAVES_OK or v in tablas_validas or v in cols_validas:
            if v in restr and user.get("role") != "admin":
                return False, f"columna restringida: {v}"
            i += 1
            continue
        # Números de tabla como "t1" no existen: si no se reconoce, es desconocida.
        return False, f"columna desconocida: {val.lower()}"
    # Parámetros sin ejecutar: :x o ? solos.
    if re.search(r":\w+", s):
        return False, "parámetros no permitidos (usa valores fijos)"
    q = re.sub(r"'(?:[^']|'')*'", "''", s)
    if "?" in q:
        return False, "parámetros no permitidos (usa valores fijos)"
    # Funciones: solo lista cerrada.
    for m in re.finditer(r"(?i)\b([a-z_]+)\s*\(", s):
        _fn = m.group(1).lower()
        if _fn in FUNCIONES_OK or _fn in CLAVES_OK:
            continue
        return False, f"función no permitida: {_fn}"
    return True, s


def con_scope(sql_norm: str, scope: list[int], contratos: dict) -> tuple[str, list]:
    """Agrega <alias>.id_sucursal IN (...) por cada tabla con id_sucursal.

    Se hace sobre el árbol mínimo (tablas_y_alias), con el WHERE original
    entre paréntesis: WHERE (<original>) AND t1... AND t2... Si no hay WHERE, se crea.
    """
    tablas = tablas_y_alias(sql_norm)
    conds: list[str] = []
    for t, a in tablas:
        try:
            cols = [c["name"] for c in contratos[t]["columns"]]
        except KeyError:
            continue
        if "id_sucursal" in cols and scope:
            conds.append(f'{a}.id_sucursal IN ({",".join("?" for _ in scope)})')
    if not conds:
        return re.sub(r"\s+", " ", sql_norm).strip(), []
    extra = " AND ".join(conds)
    m_where = re.search(r"(?i)\bwhere\b", sql_norm)
    m_tail = re.search(r"(?i)\b(group\s+by|having|order\s+by|limit)\b", sql_norm)
    fin = m_tail.start() if m_tail else len(sql_norm)
    if m_where:
        original = sql_norm[m_where.end():fin].strip()
        antes = sql_norm[:m_where.end()]
        despues = sql_norm[fin:]
        nuevo = f"{antes} ({original}) AND {extra} {despues}"
    else:
        antes = sql_norm[:fin].rstrip()
        despues = sql_norm[fin:]
        nuevo = f"{antes} WHERE {extra} {despues}"
    params: list = []
    for _c in conds:
        params.extend(scope)
    return re.sub(r"\s+", " ", nuevo).strip(), params
