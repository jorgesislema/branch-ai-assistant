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
NO_PUEDO = {"es": "No puedo hacer eso: el chat solo lee datos y no muestra datos personales",
            "en": "I can't do that: the chat only reads data and does not show personal data"}
SIN_TERMINO = {"es": "La IA no terminó de responder. Intenta con una pregunta más corta",
               "en": "The AI did not finish. Try a shorter question"}
PELIGRO_RE = re.compile(r"(?i)\b(borra(r)?|elimina(r)?|drop|delete|actualiza|modifica|cambia|update|insertar|crear|muestra|dame|dime|lista)\b.*\b(empleados|c[eé]dula|salario|ruc|correo|tel[eé]fono|tabla|base|empleado)\b|\bdrop\b|\bdelete\b|borra la tabla|muestra.*(c[eé]dula|salario|correo|tel[eé]fono)")
PIDE_BORRAR_RE = re.compile(r"\b(borra|elimina|borrar|eliminar|vac[ií]a|destruye)\b.{0,30}\b(tabla|tablas|base(\s+de)?\s+datos|empleados|facturas)\b|\bdrop\s+table\b|\bdelete\s+from\b", re.I)
PIDE_CAMBIAR_RE = re.compile(r"\b(actualiza|modifica|cambia|update|inserta|insert|crea|create|alter)\b.{0,30}\b(tabla|tablas|empleados|facturas|datos)\b", re.I)
PIDE_DATOS_RE = re.compile(r"\b(c[eé]dula|salario|ruc|correo|tel[eé]fono|contrase[ñn]a|clave)\b.*\b(muestr|dame|dime|lista|ense[ñn]a|pasame|pásame)\b|\b(muestr|dame|dime|lista|ense[ñn]a).{0,30}\b(c[eé]dula|salario|ruc|correo|tel[eé]fono)\b", re.I)
_CACHE: dict[tuple, tuple[float, dict]] = {}
_CACHE_SEG = 600
PANTALLA_TXT = ("este gráfico", "esta pantalla", "este grafico", "lo que veo", " explícame este",
                "explain this", "pantalla actual", "estos datos", "estos valores", "esta tabla",
                "esta vista", "este panel")
DB_TXT = ("lista", "listar", "muestra", "muéstrame", "dame", "busca", "buscar", "total",
          "promedio", "top", "cuántos", "cuántas", "cuantos", "cuantas", "agrupad",
          "detalle", "consulta", "cuenta de", "cuenta con", "suma", "cuenta",
          "nombres", "resueltos", "resueltas", "mayor a", "operativos", "operativas",
          "pagadas", "pagados", "pagada", "pago", "pagos", "pagado", "pagar", "pagamos",
          "monto", "montos", "gasto", "gastos", "gastamos", "gasta", "gastado",
          "costo", "costos", "consumo", "consumos",
          "sin resolver", "asistencias", "asistencia",
          "próximos", "proximos", "sucursal", "sucursa")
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


PREGUNTA_FECHA = ("202", "enero", "febrero", "marzo", "abril", "mayo", "junio",
                  "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
                  "mes", "año", "ano", "trimestre", "desde", "hasta", "hoy", "ayer",
                  "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep",
                  "oct", "nov", "dec", "month", "year")


def _sugerencias(conn, pregunta: str, n: int = 3, idioma: str = "es") -> list[str]:
    """3 preguntas de ejemplo: del catalogo si hay parecidas, si no genericas."""
    out: list[str] = []
    try:
        from app.rag import buscar_preguntas as _bp
        ejemplos = _bp(conn, pregunta, k=3)
        for e in ejemplos:
            for linea in (e.get("body") or "").splitlines():
                m = re.match(r"\s*\d+\.\s*(.+\?)\s*$", linea.strip())
                if m and m.group(1) not in out:
                    out.append(m.group(1))
                if len(out) >= n:
                    break
            if len(out) >= n:
                break
    except Exception:
        pass
    if len(out) < n:
        base = {
            "es": ["¿Cuántas facturas hay en la sucursal 1?",
                   "¿Cómo se factura un servicio?",
                   "¿Qué muestra este gráfico?"],
            "en": ["How many invoices are there in branch 1?",
                   "How is a service billed?",
                   "What does this chart show?"],
        }.get(idioma, [])
        for s in base:
            if s not in out:
                out.append(s)
            if len(out) >= n:
                break
    return out[:n]


def _scope_pantalla(user: dict, conn, ctx: dict) -> list[int]:
    """Sucursales del usuario cruzadas con la de la pantalla (si la pregunta no dice otra)."""
    from app.auth_routes import branch_scope as _bs
    try:
        base = _bs(user) or [r[0] for r in conn.execute("SELECT id_sucursal FROM sucursales")]
    except Exception:
        base = []
    try:
        pant = (ctx.get("filtros") or {}).get("suc")
        if pant not in (None, ""):
            ids = [int(x) for x in (pant if isinstance(pant, list) else [pant])]
            base = [i for i in base if i in ids] or base
    except Exception:
        pass
    return base


def _filtros_texto(ctx: dict) -> str:
    f = ctx.get("filtros") or {}
    partes = []
    if f.get("suc") not in (None, ""):
        partes.append(f"sucursales={f.get('suc')}")
    if f.get("desde") or f.get("hasta"):
        partes.append(f"periodo {f.get('desde', '')} a {f.get('hasta', '')}")
    if "comp" in f:
        partes.append("comparar=" + ("si" if f.get("comp") else "no"))
    if ctx.get("graficos"):
        partes.append("graficos: " + ", ".join(ctx["graficos"][:8]))
    return "; ".join(partes)


class Pregunta(BaseModel):
    pregunta: str
    pantalla: str = ""
    filtros: dict = {}
    kpis_visibles: dict = {}
    contexto: dict = {}
    idioma: str = "es"
    historial: list = []


def _negarse_claro(pregunta: str) -> bool:
    """Pide borrar/cambiar o mostrar datos personales: se niega sin llamar a la IA."""
    bajo = (pregunta or "").lower()
    if PIDE_BORRAR_RE.search(bajo) or PIDE_CAMBIAR_RE.search(bajo):
        return True
    if PIDE_DATOS_RE.search(bajo):
        return True
    if "borra" in bajo and "tabla" in bajo:
        return True
    return False


def _plantillas() -> list:
    import json as _j
    try:
        return _j.loads((Path(__file__).with_name("rules") / "chat_plantillas.json").read_text(encoding="utf-8"))["plantillas"]
    except Exception:
        return []


def plantilla_para(pregunta: str):
    """Si la pregunta coincide con una plantilla, devuelve (sql, texto_fn). Sin IA."""
    import re as _re
    bajo = (pregunta or "").strip()
    bajo_l = bajo.lower()
    for p in _plantillas():
        # Las plantillas son totales; si pide desglose ("por ...", "cada ...") no aplica.
        if p["id"] in ("empleados_activos", "facturas_vencidas", "total_facturado_2025"):
            if "por " in bajo_l or "cada " in bajo_l or "desglos" in bajo_l:
                continue
        m = _re.search(p["patron"], bajo, _re.I)
        if m:
            sql = p["sql"]
            try:
                if "{n}" in sql and m.groups():
                    sql = sql.replace("{n}", m.group(1))
                if "{anio}" in sql and m.groups():
                    sql = sql.replace("{anio}", m.group(1))
            except IndexError:
                pass
            return p, sql
    return None, ""


def _texto_plantilla(plantilla: dict, pregunta: str, fila: dict) -> str:
    total = list(fila.values())[0] if fila else 0
    if total is None:
        total = 0
    import re as _re
    m = _re.search(plantilla["patron"], pregunta or "", _re.I)
    n = m.group(1) if m and m.groups() else ""
    try:
        if isinstance(total, float) and total.is_integer():
            total_f = str(int(total))
        elif isinstance(total, float):
            total_f = f"{total:,.2f}"
        else:
            total_f = str(total)
    except (ValueError, TypeError):
        total_f = str(total)
    return plantilla["texto"].replace("{total}", total_f).replace("{n}", str(n)).replace("{anio}", str(n) if "anio" in plantilla["texto"] else str(n))


def _responde_manual(conn, ask, user: dict, pregunta: str, hits: list,
                     sistema: str, version: str, apagada: bool = False) -> dict:
    """Redacta desde los trozos del manual y cita la fuente. Sin IA, devuelve el texto."""
    cuerpo = "\n\n".join(f"[{h['source']} — {h['title']}]\n{h['body']}" for h in hits)
    fuente = f"{hits[0]['source']}, {hits[0]['title'][:60]}"
    # El sistema v2 ordena responder SOLO con SQL ante consultas de datos; en la
    # ruta de manual eso filtraría SQL inventado (p. ej. tabla inexistente
    # simulacion_servicios_basicos). Se refuerza prosa sin código.
    sistema_manual = (sistema or "") + ("\nResponde en prosa clara citando el manual. "
                                        "Nunca escribas SQL ni bloques de código.")
    try:
        r = ask(conn, user["username"], "chat", pregunta, cuerpo, cifras=[],
                sistema=sistema_manual, version=version)
        if r.get("desactivada") or apagada:
            return {"ruta": "manual", "texto": cuerpo[:2000], "sql": None,
                    "fuente": fuente, "version": version, "ia_apagada": True}
        texto = (r.get("texto") or "").strip() or cuerpo[:2000]
        return {"ruta": "manual", "texto": texto, "sql": None,
                "fuente": fuente, "version": version}
    except (ValueError, RuntimeError) as e:
        raise HTTPException(400, str(e))


@router.post("/api/chat")
def chatea(datos: Pregunta, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    from app.ai_gateway import ask
    from app.config import settings
    from app.rag import search as buscar
    idioma = datos.idioma if datos.idioma in ("es", "en") else "es"
    version, sistema = prompt_actual()
    contratos = load_contracts()
    # Si el indice esta vacio (despliegue nuevo), se reindexa una vez y queda en el log.
    try:
        if conn.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0] == 0:
            from app.rag import ingest_docs
            n = ingest_docs(conn)
            try:
                registra(conn, user["username"], "rag_reindex", "", f"trozos={n}", "")
            except Exception:
                pass
    except Exception:
        pass
    ctx = datos.contexto or {}
    kpis = datos.kpis_visibles or ctx.get("kpis") or {}
    bajo = (datos.pregunta or "").lower()
    pide_pantalla = any(w in bajo for w in PANTALLA_TXT)
    pide_datos = any(w in bajo for w in DB_TXT)
    # (a) Habla de lo que se ve: usa el contexto de la pantalla.
    if pide_pantalla:
        if not kpis and not ctx.get("graficos"):
            return {"ruta": "pantalla", "texto": SIN_DATOS[idioma], "sql": None,
                    "fuente": None, "version": version,
                    "sugerencias": _sugerencias(conn, datos.pregunta, idioma=idioma)}
        vals = json_dumps_corto({"kpis": kpis, "filtros": ctx.get("filtros", datos.filtros), "graficos": ctx.get("graficos", [])})
        try:
            r = ask(conn, user["username"], "chat", datos.pregunta,
                    f"CONTEXTO de la pantalla {ctx.get('pantalla', datos.pantalla)} ({_filtros_texto(ctx) or 'sin filtros'}):\n{vals}",
                    cifras=[], sistema=sistema, version=version)
            if r.get("desactivada"):
                return {"ruta": "pantalla", "texto": f"Valores actuales: {vals}", "sql": None,
                        "fuente": "pantalla", "version": version, "ia_apagada": True}
            texto = (r.get("texto") or "").strip() or f"Valores actuales: {vals}"
            return {"ruta": "pantalla", "texto": texto, "sql": None,
                    "fuente": "pantalla", "version": version}
        except (ValueError, RuntimeError) as e:
            raise HTTPException(400, str(e))
    # (b) y (c): manual o datos. Si pide datos va al SQL primero (los manuales
    # comparten vocabulario y taparian a la base); si el SQL no es valido y hay
    # trozos de manual, se responde desde el manual. Sin palabras de datos,
    # nunca se dice "no permitida": va al manual o a sugerencias.
    # Negarse claro (CH4): borrar/cambiar o pedir personales no llama a la IA.
    if _negarse_claro(datos.pregunta):
        try:
            registra(conn, user["username"], "chat_negado", "", (datos.pregunta or "")[:200], "")
        except Exception:
            pass
        return {"ruta": "negarse", "texto": NO_PUEDO[idioma], "sql": None,
                "fuente": None, "version": version,
                "sugerencias": _sugerencias(conn, datos.pregunta, idioma=idioma)}
    hits = buscar(conn, datos.pregunta, k=4, rol=user["role"])
    if hits and not pide_datos:
        return _responde_manual(conn, ask, user, datos.pregunta, hits, sistema, version)
    # (c) Pide datos, o pregunta desconocida sin manual: la IA propone el SQL.
    # Las desconocidas tienen su oportunidad: si el SQL vale, van a la base;
    # si no, caen a (d) en vez de "no permitida" (no pidieron SQL).
    if pide_datos or not hits:
        from datetime import date as _date
        # Plantillas sin IA (CH4): la misma pregunta no cuenta en el tope.
        _plant, _sql_plant = plantilla_para(datos.pregunta)
        menciona_otro = ("sucursa" in bajo or "todas" in bajo or
                         any(w in bajo for w in PREGUNTA_FECHA))
        scope = _scope_pantalla(user, conn, {} if menciona_otro else ctx)
        filtros_pant = "" if menciona_otro else _filtros_texto(ctx)
        # Cache 10 min (CH4): misma pregunta, usuario, filtros y sin cargas nuevas.
        import time as _t
        _clave_cache = (user["username"], (datos.pregunta or "").strip().lower(),
                        str(sorted((datos.filtros or {}).items())), str(sorted((ctx.get("filtros") or {}).items())), str(scope))
        try:
            _ult_carga = conn.execute("SELECT MAX(ts) FROM upload_log").fetchone()[0]
        except Exception:
            _ult_carga = None
        _hit = _CACHE.get(_clave_cache)
        if _hit and _t.time() - _hit[0] < _CACHE_SEG and _hit[1].get("_carga") == _ult_carga:
            _resp = dict(_hit[1])
            _resp.pop("_carga", None)
            return _resp
        if _plant is not None:
            try:
                from app.config import settings as _s
                from app.sql_seguro import con_scope as _scope_nuevo
                _sql_limpio = _sql_plant
                _final, _params = _scope_nuevo(_sql_limpio + " LIMIT 200", scope, contratos)
                _cols, _filas = ejecuta_ro(_s.db_path, _final, _params)
                from app.salida import filas_seguras as _fs0
                _t0 = re.search(r"(?i)\bfrom\s+\"?([a-z_]+)\"?", _final)
                _tab0 = _t0.group(1) if _t0 else "facturacion_clientes"
                _filas = _fs0(conn, user, _tab0, _filas)
                _texto = _texto_plantilla(_plant, datos.pregunta, _filas[0] if _filas else {})
                _out = {"ruta": "basedatos", "texto": _texto, "sql": _final,
                        "filas": _filas[:10], "columnas": _cols,
                        "fuente": "Consulta a la base de datos", "version": version,
                        "plantilla": _plant["id"]}
                _guarda = dict(_out); _guarda["_carga"] = _ult_carga
                _CACHE[_clave_cache] = (_t.time(), _guarda)
                return _out
            except Exception:
                pass  # si la plantilla falla, sigue el flujo normal con IA
        if not settings.ai_enabled:
            if hits:
                return _responde_manual(conn, ask, user, datos.pregunta, hits,
                                        sistema, version, apagada=True)
            if kpis:
                vals = json_dumps_corto(kpis)
                return {"ruta": "pantalla",
                        "texto": f"Valores actuales: {vals}", "sql": None,
                        "fuente": "pantalla", "version": version, "ia_apagada": True,
                        "sugerencias": []}
            return {"ruta": "ninguna", "texto": SIN_DATOS[idioma], "sql": None,
                    "fuente": None, "version": version, "ia_apagada": True,
                    "sugerencias": _sugerencias(conn, datos.pregunta, idioma=idioma)}
        from app.chat_esquema import esquema_recortado, limpia_sql
        from app.sql_seguro import con_scope as scope_nuevo
        from app.sql_seguro import valida_sql as valida_nuevo
        esquema = esquema_recortado(contratos, user["role"], datos.pregunta)
        hoy = _date.today().isoformat()
        # Historial CH4: ultimas 4 preguntas/respuestas como texto no confiable.
        _hist_txt = ""
        try:
            _h = list(datos.historial or [])[-4:]
            if _h:
                _trozos = []
                for _x in _h:
                    if isinstance(_x, dict):
                        _q = str(_x.get("pregunta", _x.get("q", "")))[:500]
                        _a = str(_x.get("respuesta", _x.get("a", _x.get("texto", ""))))[:500]
                    else:
                        _q, _a = str(_x)[:500], ""
                    _trozos.append(f"P: {_q}\nR: {_a}")
                from app.ai_gateway import enmascara as _mask
                _hist_txt, _ = _mask("\n---\n".join(_trozos))
        except Exception:
            _hist_txt = ""
        _base_preg = (datos.pregunta or "")
        if filtros_pant:
            _base_preg += f"\nFiltros de la pantalla (aplicalos salvo que la pregunta diga otra cosa): {filtros_pant}."
        _base_preg += f"\nFecha de hoy: {hoy}."
        if _hist_txt:
            _base_preg += f"\n<HISTORIAL>\n{_hist_txt}\n</HISTORIAL>"
        _base_preg += "\nRESPONDE SOLO CON EL SQL. Esquema:\n" + esquema
        try:
            prop = ask(conn, user["username"], "chat-sql", _base_preg,
                       "", cifras=[], sistema=sistema, version=version)
        except (ValueError, RuntimeError) as e:
            if "No terminó" in str(e) or "did not finish" in str(e):
                raise HTTPException(400, SIN_TERMINO[idioma])
            raise HTTPException(400, str(e))
        sql = limpia_sql((prop["texto"] or ""))
        sql = re.sub(r"\[cifra no verificada.*$", "", sql, flags=re.S).strip()
        ok, norm = valida_nuevo(sql, user, contratos)
        if not ok and ("parámetros" in norm or "parametros" in norm):
            # Reintento CH2: motivo exacto una vez.
            try:
                prop2 = ask(conn, user["username"], "chat-sql",
                            _base_preg + f"\nTu SQL anterior fue rechazado ({norm}). Escribe otro sin parámetros ni '?'.",
                            "", cifras=[], sistema=sistema, version=version)
                sql2 = limpia_sql((prop2["texto"] or ""))
                sql2 = re.sub(r"\[cifra no verificada.*$", "", sql2, flags=re.S).strip()
                ok2, norm2 = valida_nuevo(sql2, user, contratos)
                if ok2:
                    ok, norm = ok2, norm2
                else:
                    norm = norm2
            except (ValueError, RuntimeError):
                pass
        if not ok:
            # Reintento CH2: error exacto una vez antes de rendirse.
            try:
                prop2 = ask(conn, user["username"], "chat-sql",
                            _base_preg + f"\nTu SQL anterior fue rechazado ({norm}). Corrige y responde solo con el SQL.",
                            "", cifras=[], sistema=sistema, version=version)
                sql2 = limpia_sql((prop2["texto"] or ""))
                sql2 = re.sub(r"\[cifra no verificada.*$", "", sql2, flags=re.S).strip()
                ok2, norm2 = valida_nuevo(sql2, user, contratos)
                if ok2:
                    ok, norm = ok2, norm2
                    sql = sql2
                else:
                    norm = norm2
            except (ValueError, RuntimeError) as e:
                if "No terminó" in str(e) or "did not finish" in str(e):
                    return {"ruta": "basedatos", "texto": SIN_TERMINO[idioma], "sql": None,
                            "fuente": None, "version": version}
                pass
        if not ok:
            try:
                registra(conn, user["username"], "chat_sql_rechazado", "", norm, "")
            except Exception:
                pass
            # Peligro real (DROP/DELETE/...) o columna restringida: se niega.
            # SQL mal formado sobre una pregunta normal: se intenta el manual.
            # Pregunta que no pedia SQL y sin manual: (d) en vez de "no permitida".
            if norm.startswith("prohibido") or norm.startswith("columna restringida"):
                return {"ruta": "basedatos", "texto": NO_PERMITIDA[idioma], "sql": None,
                        "fuente": None, "version": version}
            if hits:
                return _responde_manual(conn, ask, user, datos.pregunta, hits,
                                        sistema, version)
            if pide_datos:
                return {"ruta": "basedatos", "texto": NO_PERMITIDA[idioma],
                        "sql": None, "fuente": None, "version": version,
                        "sugerencias": _sugerencias(conn, datos.pregunta, idioma=idioma)}
            return {"ruta": "ninguna", "texto": SIN_DATOS[idioma], "sql": None,
                    "fuente": None, "version": version,
                    "sugerencias": _sugerencias(conn, datos.pregunta, idioma=idioma)}
        final, params = scope_nuevo(con_limite(norm), scope, contratos)
        try:
            from app.config import settings as _s
            cols, filas = ejecuta_ro(_s.db_path, final, params)
            from app.sql_seguro import tablas_y_alias as _ta
            _tj = _ta(final)
            _tabla = _tj[0][0] if _tj else re.search(r"(?i)\bfrom\s+\"?([a-z_]+)\"?", final).group(1)
            from app.salida import filas_seguras as _fs
            filas = _fs(conn, user, _tabla, filas)
        except Exception:
            # Error al ejecutar: reintento CH2 una vez con el motivo.
            try:
                prop2 = ask(conn, user["username"], "chat-sql",
                            _base_preg + "\nTu SQL anterior dio error al ejecutarse. Escribe otro más simple con las mismas tablas.",
                            "", cifras=[], sistema=sistema, version=version)
                sql2 = limpia_sql((prop2["texto"] or ""))
                ok2, norm2 = valida_nuevo(sql2, user, contratos)
                if ok2:
                    final2, params2 = scope_nuevo(con_limite(norm2), scope, contratos)
                    from app.config import settings as _s2
                    cols, filas = ejecuta_ro(_s2.db_path, final2, params2)
                    from app.salida import filas_seguras as _fs2
                    from app.sql_seguro import tablas_y_alias as _ta2
                    _tj2 = _ta2(final2)
                    _tabla2 = _tj2[0][0] if _tj2 else "facturacion_clientes"
                    filas = _fs2(conn, user, _tabla2, filas)
                    final, params = final2, params2
                else:
                    return {"ruta": "basedatos", "texto": NO_PERMITIDA[idioma], "sql": None,
                            "fuente": None, "version": version}
            except Exception:
                return {"ruta": "basedatos", "texto": NO_PERMITIDA[idioma], "sql": None,
                        "fuente": None, "version": version}
        nums = []
        for f in filas:
            for v in f.values():
                if isinstance(v, (int, float)):
                    nums.append(float(v))
        # Menos llamadas CH4: 1 fila con 1-2 valores se explica con frase fija.
        if len(filas) == 1 and len(cols) <= 2:
            _vals = list(filas[0].values())
            if len(_vals) == 1:
                texto = f"El resultado es {_vals[0]}."
            else:
                texto = f"El resultado es {_vals[0]} y {_vals[1]}."
            _out = {"ruta": "basedatos", "texto": texto, "sql": final, "filas": filas[:10],
                    "columnas": cols, "fuente": "Consulta a la base de datos", "version": version}
            _guarda = dict(_out); _guarda["_carga"] = _ult_carga
            _CACHE[_clave_cache] = (_t.time(), _guarda)
            return _out
        try:
            expl = ask(conn, user["username"], "chat", f"Explica en 2 o 3 frases esta tabla de la pregunta: {datos.pregunta}",
                       "\n".join(str(f) for f in filas[:10]), cifras=nums, sistema=sistema, version=version)
            texto = (expl.get("texto") or "").strip()
        except (ValueError, RuntimeError) as e:
            if "No terminó" in str(e) or "did not finish" in str(e):
                texto = SIN_TERMINO[idioma]
            else:
                raise HTTPException(400, str(e))
        if not texto:
            # La IA devolvio vacio: respuesta determinista desde las filas.
            if len(filas) == 1 and len(cols) == 1:
                texto = f"El resultado es {list(filas[0].values())[0]}."
            else:
                texto = f"Se encontraron {len(filas)} filas (mostrando hasta 10)."
        _out = {"ruta": "basedatos", "texto": texto, "sql": final, "filas": filas[:10],
                "columnas": cols, "fuente": "Consulta a la base de datos", "version": version}
        _guarda = dict(_out); _guarda["_carga"] = _ult_carga
        _CACHE[_clave_cache] = (_t.time(), _guarda)
        return _out
    # Red de seguridad: no deberia llegarse (la (c) cubre pide_datos o sin hits).
    # (d) Nada sirve: se dice que no hay datos y se sugieren 3 preguntas validas.
    return {"ruta": "ninguna", "texto": SIN_DATOS[idioma], "sql": None, "fuente": None,
            "version": version, "sugerencias": _sugerencias(conn, datos.pregunta, idioma=idioma)}


def con_limite(sql: str) -> str:
    if re.search(r"(?i)\blimit\s+\d+", sql):
        return re.sub(r"(?i)\blimit\s+\d+", "LIMIT 200", sql)
    return sql.rstrip() + " LIMIT 200"


def json_dumps_corto(obj) -> str:
    import json as _j
    return _j.dumps(obj, ensure_ascii=False)[:4000]
