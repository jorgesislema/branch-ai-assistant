"""Bitacora con cadena de hashes y ancla diaria en archivo aparte."""
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config import settings

GUAYAQUIL = ZoneInfo("America/Guayaquil")
GENESIS = "GENESIS"


def ahora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ultimo_hash(conn) -> str:
    fila = conn.execute("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    return fila[0] if fila else GENESIS


def registra(conn, usuario: str | None, accion: str, objeto: str = "", detalle: str = "", ip: str = "") -> int:
    """Agrega una fila con hash encadenado. Nunca guardar claves ni tokens aqui."""
    ts = ahora_utc()
    prev = _ultimo_hash(conn)
    base = "|".join([prev, ts, usuario or "", accion, objeto or "", detalle or "", ip or ""])
    h = hashlib.sha256(base.encode("utf-8")).hexdigest()
    cur = conn.execute(
        'INSERT INTO audit_log (ts, username, action, target, detail, ip, prev_hash, hash)'
        ' VALUES (?,?,?,?,?,?,?,?)',
        (ts, usuario, accion, objeto, detalle, ip, prev, h),
    )
    conn.commit()
    fija_ancla(conn)
    return int(cur.lastrowid)


def verifica(conn) -> tuple[bool, int | None]:
    """Recorre la cadena. Devuelve (integra, id_donde_se_rompe o None)."""
    prev = GENESIS
    for r in conn.execute("SELECT id, ts, username, action, target, detail, ip, prev_hash, hash FROM audit_log ORDER BY id"):
        _id, ts, usuario, accion, objeto, detalle, ip, prev_g, h = r
        if prev_g != prev:
            return False, int(_id)
        base = "|".join([prev, ts, usuario or "", accion or "", objeto or "", detalle or "", ip or ""])
        if hashlib.sha256(base.encode("utf-8")).hexdigest() != h:
            return False, int(_id)
        prev = h
    return True, None


def ruta_ancla() -> Path:
    from app.config import settings as s
    root = Path(s.db_path).parent if hasattr(s, "db_path") else Path("data")
    return root / "audit_anchor.txt"


def fija_ancla(conn) -> None:
    """Guarda el ultimo hash del dia en un archivo solo de agregado."""
    try:
        fila = conn.execute("SELECT substr(ts,1,10), hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
        if not fila:
            return
        dia, h = fila
        ruta = ruta_ancla()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        if ruta.exists():
            for linea in ruta.read_text(encoding="utf-8").splitlines():
                if linea.startswith(dia + " "):
                    if linea.strip() == f"{dia} {h}":
                        return
                    break
        with open(ruta, "a", encoding="utf-8") as fh:
            fh.write(f"{dia} {h}\n")
    except Exception:
        return


def ancla_ok(conn) -> bool:
    """Si se reescribe toda la cadena, los hashes del ancla ya no estan en la base."""
    try:
        ruta = ruta_ancla()
        if not ruta.exists():
            return True
        lineas = [l.strip() for l in ruta.read_text(encoding="utf-8").splitlines() if l.strip()]
        if not lineas:
            return True
        validos = {r[0] for r in conn.execute("SELECT hash FROM audit_log")}
        return all(l.split(" ", 1)[1] in validos for l in lineas if " " in l)
    except Exception:
        return False
