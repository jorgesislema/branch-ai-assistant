"""RAG sobre manuales: trozos por titulos en FTS5, sin embeddings de pago.

Cada manual tiene un nivel de acceso por rol (RR.HH. solo admin y gerente).
"""
import re
from pathlib import Path

TODOS = ("admin", "gerente", "analista", "auditor")
SOLO_JEFES = ("admin", "gerente")
DOCS = Path(__file__).resolve().parent.parent / "data" / "raw" / "documentos"
PREGUNTAS = Path(__file__).resolve().parent.parent / "data" / "raw" / "preguntas" / "catalogo_preguntas_chatbot.md"

STOP = {"el", "la", "los", "las", "de", "del", "en", "y", "o", "u", "que", "qué", "como", "cómo",
        "por", "para", "con", "sin", "una", "uno", "su", "sus", "se", "al", "es", "son", "hay",
        "the", "a", "an", "of", "to", "is", "are", "un", "una", "me", "mi", "este", "esta"}


def _fuentes() -> list[tuple[Path, str, tuple]]:
    docs = sorted(DOCS.glob("*.md"))
    out = []
    for p in docs:
        rol = SOLO_JEFES if "recursos humanos" in p.stem.lower() else TODOS
        out.append((p, p.name, rol))
    if PREGUNTAS.exists():
        out.append((PREGUNTAS, PREGUNTAS.name, TODOS))
    return out


def permiso(fuente: str) -> tuple:
    """Roles que pueden leer cada manual."""
    if "recursos humanos" in fuente.lower():
        return SOLO_JEFES
    return TODOS


def trocear(texto: str) -> list[tuple[str, str]]:
    """Parte por títulos (##, ###) en trozos de 150 a 300 palabras."""
    partes = re.split(r"(?m)^#{1,3}\s+(.*)$", texto)
    secc = []
    for i in range(1, len(partes), 2):
        titulo = partes[i].strip()
        cuerpo = partes[i + 1] if i + 1 < len(partes) else ""
        secc.append((titulo, cuerpo))
    if not secc:
        secc = [("", texto)]
    trozos: list[tuple[str, str]] = []
    titulo, acum = secc[0][0], ""
    for t, cuerpo in secc:
        for parrafo in re.split(r"\n\s*\n", cuerpo):
            palabras = parrafo.split()
            if not palabras:
                continue
            if len(acum.split()) + len(palabras) > 300 and len(acum.split()) >= 150:
                trozos.append((titulo, acum.strip()))
                titulo, acum = t, ""
            acum += (" " if acum else "") + " ".join(palabras)
            if t != titulo and len(acum.split()) >= 150:
                pass
        if len(acum.split()) >= 300:
            trozos.append((titulo, acum.strip()))
            titulo, acum = t, ""
        elif t != titulo and len(acum.split()) >= 150:
            trozos.append((titulo, acum.strip()))
            titulo, acum = t, ""
        else:
            titulo = titulo or t
    if acum.strip():
        trozos.append((titulo, acum.strip()))
    return [(t or "General", b) for t, b in trozos if len(b.split()) >= 20]


def ingest_docs(conn) -> int:
    """Lee los manuales y llena rag_chunks + rag_fts. Devuelve trozos guardados."""
    conn.execute("DELETE FROM rag_chunks")
    try:
        conn.execute("DELETE FROM rag_fts")
    except Exception:
        pass
    n = 0
    for ruta, fuente, _rol in _fuentes():
        try:
            texto = ruta.read_text(encoding="utf-8")
        except (FileNotFoundError, OSError):
            continue
        for titulo, cuerpo in trocear(texto):
            conn.execute("INSERT INTO rag_chunks (source, title, body) VALUES (?,?,?)",
                         (fuente, f"{ruta.stem} — {titulo}"[:200], cuerpo))
            n += 1
    conn.execute("INSERT INTO rag_fts(rowid, title, body) SELECT id, title, body FROM rag_chunks")
    conn.commit()
    return n


def _terminos(pregunta: str) -> list[str]:
    toks = re.findall(r"[a-záéíóúñü]+", pregunta.lower())
    vistos = []
    for t in toks:
        if t not in STOP and len(t) > 2 and t not in vistos:
            vistos.append(t)
    return vistos[:12]


def search(conn, pregunta: str, k: int = 4, rol: str | None = None, solo_manuales: bool = True) -> list[dict]:
    """Busca trozos con FTS5 (BM25). Sin puntaje suficiente devuelve vacío.

    El catálogo de preguntas está indexado pero fuera de la búsqueda de manuales;
    se consulta aparte con buscar_preguntas() como ejemplos de preguntas válidas.
    """
    terms = _terminos(pregunta)
    if not terms:
        return []
    consulta = " OR ".join(f'"{t}"*' for t in terms)
    extra = " AND c.source NOT LIKE 'catalogo%'" if solo_manuales else ""
    try:
        filas = conn.execute(
            "SELECT c.id AS rowid, c.title AS title, bm25(rag_fts) AS p FROM rag_chunks c JOIN rag_fts ON rag_fts.rowid=c.id "
            "WHERE rag_fts MATCH ?" + extra + " ORDER BY p LIMIT ?",
            (consulta, k * 3)).fetchall()
    except Exception:
        return []
    if not filas or filas[0]["p"] > -0.5:
        return []
    salida = []
    for r in filas[:k]:
        trozo = conn.execute("SELECT source, title, body FROM rag_chunks WHERE id=?", (r["rowid"],)).fetchone()
        if not trozo:
            continue
        if rol and rol not in permiso(trozo["source"]):
            continue
        salida.append({"source": trozo["source"], "title": trozo["title"],
                       "body": trozo["body"][:1200], "score": round(r["p"], 3)})
        if len(salida) >= k:
            break
    return salida


def buscar_preguntas(conn, pregunta: str, k: int = 4) -> list[dict]:
    """Ejemplos del catálogo de preguntas parecidas (para el chat)."""
    terms = _terminos(pregunta)
    if not terms:
        return []
    consulta = " OR ".join(f'"{t}"*' for t in terms)
    try:
        filas = conn.execute(
            "SELECT c.id AS rowid, c.title AS title, bm25(rag_fts) AS p FROM rag_chunks c JOIN rag_fts ON rag_fts.rowid=c.id "
            "WHERE rag_fts MATCH ? AND c.source LIKE 'catalogo%' ORDER BY p LIMIT ?",
            (consulta, k)).fetchall()
    except Exception:
        return []
    salida = []
    for r in filas:
        trozo = conn.execute("SELECT source, title, body FROM rag_chunks WHERE id=?", (r["rowid"],)).fetchone()
        if trozo:
            salida.append({"source": trozo["source"], "title": trozo["title"],
                           "body": trozo["body"][:600], "score": round(r["p"], 3)})
    return salida
