"""Chat en burbuja: RAG, SQL validado o explicar la pantalla. La IA solo da texto."""
import re
import sqlite3
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.audit import registra
from app.auth_routes import branch_scope, get_db, require_csrf, require_login
from app.contracts import load_contracts

router = APIRouter()
PROMPTS_DIR = Path(__file__).with_name("prompts")
SIN_DATOS = {"es": "No tengo datos para responder eso", "en": "I don't have data to answer that"}
NO_PERMITIDA = {"es": "Esa consulta no está permitida", "en": "That query is not allowed"}
PANTALLA_TXT = ("este gráfico", "esta pantalla", "este grafico", "lo que veo", " explícame este",
                "explain this", "pantalla actual", "estos datos", "estos valores", "esta tabla",
                "esta vista", "este panel")
DB_TXT = ("lista", "listar", "muestra", "muéstrame", "dame", "busca", "buscar", "total",
          "promedio", "top", "cuántos", "cuántas", "cuantos", "cuantas", "agrupad",
          "detalle", "consulta", "cuenta de", "cuenta con", "suma", "cuenta",
          "nombres", "resueltos", "resueltas", "mayor a", "operativos", "operativas",
          "pagadas", "pagados", "pagada", "sin resolver", "asistencias", "asistencia",
          "próximos", "proximos")
FUNCIONES = {"count", "sum", "avg", "min", "max"}


def ruta_para(pregunta: str, kpis: dict) -> str:
    bajo = (pregunta or "").lower()
    if kpis and any(w in bajo for w in PANTALLA_TXT):
        return "pantalla"
    if any(w in bajo for w in DB_TXT):
        return "basedatos"
    return "manual_o_datos"


def prompt_actual() -> tuple[str, str]:
    """Última versión del prompt del sistema en app/prompts/."""
    cands = sorted(PROMPTS_DIR.glob("sistema_v*.md"))
    if not cands:
        return "v1", ""
    p = cands[-1]
    m = re.search(r"sistema_(v\d+)\.md", p.name)
    return (m.group(1) if m else "v1"), p.read_text(encoding="utf-8")


def valida_sql(sql: str, user: dict, contratos: dict) -> tuple[bool, str]:
    """Valida SELECT de una sola tabla: tablas/columnas del contrato, sin PII para el rol."""
    s = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    s = re.sub(r"(?m)--[^\n]*", " ", s).strip()
    if s.endswith(";"):
        s = s[:-1].strip()
    if ";" in s or not re.match(r"(?i)^select\b", s):
        return False, "solo SELECT de una sentencia"
    if len(re.findall(r"(?i)\bselect\b", s)) > 1:
        return False, "una sola sentencia"
    bajo = s.lower()
    for mala in ("insert", "update", "delete", "drop", "alter", "create", "attach", "detach",
                 "pragma", "vacuum", "replace", "union", "join", "--"):
        if re.search(r"\b" + mala + r"\b", bajo):
            return False, f"prohibido: {mala}"
    m = re.search(r"(?i)\bfrom\s+\"?([a-z_]+)\"?", s)
    if not m or m.group(1) not in contratos:
        return False, "tabla desconocida"
    tabla = m.group(1)
    cols = {c["name"]: c for c in contratos[tabla]["columns"]}
    sel = re.search(r"(?i)^select\s+(.*?)\bfrom\b", s, re.S)
    if not sel:
        return False, "sin columnas"
    if "*" in sel.group(1).replace("(*)", ""):
        return False, "lista las columnas, sin *"
    for ident in re.findall(r"[a-z_áéíóúñ]+", sel.group(1).lower()):
        if ident in FUNCIONES or ident in ("as", "distinct", "y", "e"):
            continue
        if ident not in cols:
            return False, f"columna desconocida: {ident}"
        c = cols[ident]
        if c.get("classification") == "restricted" and user["role"] != "admin":
            return False, f"columna restringida: {ident}"
    resto = s[sel.end():]
    for ident in re.findall(r"[a-z_áéíóúñ]+", resto.lower()):
        if ident in cols and cols[ident].get("classification") == "restricted" and user["role"] != "admin":
            return False, f"columna restringida: {ident}"
    return True, s


def con_scope(sql: str, tabla: str, scope: list[int]) -> tuple[str, list]:
    """Agrega el filtro obligatorio de sucursal del usuario."""
    from app.contracts import load_contracts
    cols = [c["name"] for c in load_contracts()[tabla]["columns"]]
    if "id_sucursal" not in cols or not scope:
        return sql, []
    cond = f'id_sucursal IN ({",".join("?" for _ in scope)})'
    m = re.search(r"(?i)\b(group\s+by|order\s+by|limit)\b", sql)
    if re.search(r"(?i)\bwhere\b", sql):
        sql = (sql[:m.start()] + f" AND {cond} " + sql[m.start():]) if m else (sql + f" AND {cond}")
    else:
        sql = (sql[:m.start()] + f" WHERE {cond} " + sql[m.start():]) if m else (sql + f" WHERE {cond}")
    return re.sub(r"\s+", " ", sql).strip(), scope


def ejecuta_ro(db_path, sql: str, params: list, tope_s: int = 3) -> tuple[list, list]:
    uri = f"file:{db_path}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        t0 = time.time()
        conn.set_progress_handler(lambda: 1 if time.time() - t0 > tope_s else 0, 10000)
        cur = conn.execute(sql, params)
        cols = [d[0] for d in cur.description or []]
        filas = [dict(r) for r in cur.fetchmany(200)]
        return cols, filas
    finally:
        try:
            conn.close()
        except Exception:
            pass


class Pregunta(BaseModel):
    pregunta: str
    pantalla: str = ""
    filtros: dict = {}
    kpis_visibles: dict = {}
    idioma: str = "es"


@router.post("/api/chat")
def chatea(datos: Pregunta, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    from app.ai_gateway import ask
    from app.config import settings
    from app.rag import search as buscar
    idioma = datos.idioma if datos.idioma in ("es", "en") else "es"
    version, sistema = prompt_actual()
    contratos = load_contracts()
    ruta = ruta_para(datos.pregunta, datos.kpis_visibles)
    hits: list = []
    if ruta == "manual_o_datos":
        hits = buscar(conn, datos.pregunta, k=4, rol=user["role"])
        if hits:
            ruta = "manual"
        elif datos.kpis_visibles:
            ruta = "pantalla"
        else:
            ruta = "basedatos"
    if ruta == "pantalla":
        if not datos.kpis_visibles:
            return {"ruta": "pantalla", "texto": SIN_DATOS[idioma], "sql": None, "fuente": None, "version": version}
        vals = json_dumps_corto(datos.kpis_visibles)
        try:
            r = ask(conn, user["username"], "chat", datos.pregunta,
                    f"VALORES de la pantalla {datos.pantalla} con filtros {datos.filtros}:\n{vals}",
                    cifras=[], sistema=sistema, version=version)
            return {"ruta": "pantalla", "texto": r["texto"], "sql": None, "fuente": "pantalla", "version": version}
        except (ValueError, RuntimeError) as e:
            raise HTTPException(400, str(e))
    if hits:
        cuerpo = "\n\n".join(f"[{h['source']} — {h['title']}]\n{h['body']}" for h in hits)
        fuente = f"{hits[0]['source']}, {hits[0]['title'][:60]}"
        try:
            r = ask(conn, user["username"], "chat", datos.pregunta, cuerpo, cifras=[],
                    sistema=sistema, version=version)
            return {"ruta": "manual", "texto": r["texto"], "sql": None, "fuente": fuente, "version": version}
        except (ValueError, RuntimeError) as e:
            raise HTTPException(400, str(e))
    if not settings.ai_enabled:
        return {"ruta": "basedatos", "texto": SIN_DATOS[idioma], "sql": None, "fuente": None, "version": version}
    esquema = "; ".join(f'{t}({", ".join(c["name"] for c in contratos[t]["columns"][:6])}...)' for t in list(contratos)[:13])
    try:
        prop = ask(conn, user["username"], "chat-sql",
                   datos.pregunta + "\nRESPONDE SOLO CON EL SQL. Esquema: " + esquema,
                   "", cifras=[], sistema=sistema, version=version)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(400, str(e))
    sql = (prop["texto"] or "").strip().strip("`").strip()
    sql = re.sub(r"\[cifra no verificada.*$", "", sql, flags=re.S).strip()
    ok, norm = valida_sql(sql, user, contratos)
    if not ok:
        try:
            registra(conn, user["username"], "chat_sql_rechazado", "", norm, "")
        except Exception:
            pass
        return {"ruta": "basedatos", "texto": NO_PERMITIDA[idioma], "sql": None, "fuente": None, "version": version}
    m = re.search(r"(?i)\bfrom\s+\"?([a-z_]+)\"?", norm)
    tabla = m.group(1)
    try:
        from app.auth_routes import branch_scope as _bs
        scope = _bs(user) or [r[0] for r in conn.execute("SELECT id_sucursal FROM sucursales")]
    except Exception:
        scope = []
    final, params = con_scope(con_limite(norm), tabla, scope)
    try:
        from app.config import settings as _s
        cols, filas = ejecuta_ro(_s.db_path, final, params)
        from app.salida import filas_seguras as _fs
        filas = _fs(conn, user, tabla, filas)
    except Exception:
        return {"ruta": "basedatos", "texto": NO_PERMITIDA[idioma], "sql": None, "fuente": None, "version": version}
    nums = []
    for f in filas:
        for v in f.values():
            if isinstance(v, (int, float)):
                nums.append(float(v))
    try:
        expl = ask(conn, user["username"], "chat", f"Explica en 2 o 3 frases esta tabla de la pregunta: {datos.pregunta}",
                   "\n".join(str(f) for f in filas[:10]), cifras=nums, sistema=sistema, version=version)
        texto = expl["texto"]
    except (ValueError, RuntimeError) as e:
        raise HTTPException(400, str(e))
    return {"ruta": "basedatos", "texto": texto, "sql": final, "filas": filas[:10], "columnas": cols,
            "fuente": "Consulta a la base de datos", "version": version}


def con_limite(sql: str) -> str:
    if re.search(r"(?i)\blimit\s+\d+", sql):
        return re.sub(r"(?i)\blimit\s+\d+", "LIMIT 200", sql)
    return sql.rstrip() + " LIMIT 200"


def json_dumps_corto(obj) -> str:
    import json as _j
    return _j.dumps(obj, ensure_ascii=False)[:4000]
