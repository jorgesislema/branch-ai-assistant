"""Copia de seguridad cifrada de la base SQLite.

Uso:
  python tools/backup.py                      (clave de BACKUP_KEY o la pide en consola)
  python tools/backup.py --db OTRA.db         (base distinta, para pruebas)
  python tools/backup.py --dest data/backups  (carpeta de destino)

Copia consistente con la API de backup de SQLite, cifrada con Fernet
(AES-128-CBC + HMAC-SHA256) y clave derivada con scrypt. Cada copia trae un
.sha256 del archivo cifrado; si un byte cambia, la restauración se rechaza.
Rotación: 7 diarias, 4 semanales y 12 mensuales en data/backups/.
"""
import argparse
import base64
import getpass
import hashlib
import re
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402

try:
    GUAYAQUIL = ZoneInfo("America/Guayaquil")
except Exception:
    # Windows sin tzdata: UTC-5 fijo (Guayaquil no usa horario de verano).
    from datetime import timedelta, timezone
    GUAYAQUIL = timezone(timedelta(hours=-5))
VERSION = b"BKP1"

NOMBRE_RE = re.compile(r"branch_(\d{8})_(\d{4})\.sqlite\.enc")


def clave_fernet(secreto: str, sal: bytes) -> bytes:
    """Deriva la clave Fernet con scrypt de la librería estándar."""
    cruda = hashlib.scrypt(secreto.encode("utf-8"), salt=sal, n=2**14, r=8, p=1, dklen=32)
    return base64.urlsafe_b64encode(cruda)


def cifrar(datos: bytes, secreto: str) -> bytes:
    from cryptography.fernet import Fernet
    import os
    sal = os.urandom(16)
    token = Fernet(clave_fernet(secreto, sal)).encrypt(datos)
    return VERSION + sal + token


def descifrar(blob: bytes, secreto: str) -> bytes:
    from cryptography.fernet import Fernet, InvalidToken
    if blob[:4] != VERSION or len(blob) < 20:
        raise ValueError("respaldo alterado o formato desconocido")
    sal, token = blob[4:20], blob[20:]
    try:
        return Fernet(clave_fernet(secreto, sal)).decrypt(token)
    except InvalidToken:
        raise ValueError("respaldo alterado o clave incorrecta")


def copiar_consistente(origen: Path, destino: Path) -> None:
    """Copia con la API de backup de SQLite (consistente aunque haya uso)."""
    src = sqlite3.connect(str(origen), timeout=15)
    try:
        dst = sqlite3.connect(str(destino))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def sha256_archivo(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


def conteos(conn: sqlite3.Connection) -> dict[str, int]:
    tablas = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    return {t: int(conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]) for t in tablas}


def podar(destino: Path, diarias: int = 7, semanales: int = 4, mensuales: int = 12) -> dict:
    """Rotación: 7 diarias, 4 semanales y 12 mensuales. Devuelve conservadas y borradas."""
    archivos = []
    for p in destino.glob("branch_*.sqlite.enc"):
        m = NOMBRE_RE.fullmatch(p.name)
        if m:
            archivos.append((m.group(1) + m.group(2), p))
    archivos.sort(reverse=True)
    keep: set[Path] = set()
    dias = sorted({f[0][:8] for f in archivos}, reverse=True)[:diarias]
    for _ts, p in archivos:
        if _ts[:8] in dias:
            keep.add(p)
    semanas: list[str] = []
    for _ts, p in archivos:
        if p in keep:
            continue
        anio, mes, dia = int(_ts[:4]), int(_ts[4:6]), int(_ts[6:8])
        sem = datetime(anio, mes, dia).isocalendar()[:2]
        if sem not in semanas and len(semanas) < semanales:
            semanas.append(sem)
            keep.add(p)
    meses: list[str] = []
    for _ts, p in archivos:
        if p in keep:
            continue
        if _ts[:6] not in meses and len(meses) < mensuales:
            meses.append(_ts[:6])
            keep.add(p)
    borradas = []
    for _ts, p in archivos:
        if p not in keep:
            p.unlink(missing_ok=True)
            Path(str(p) + ".sha256").unlink(missing_ok=True)
            borradas.append(p.name)
    return {"conservadas": sorted(p.name for _ts, p in archivos if p in keep), "borradas": sorted(borradas)}


def hacer_backup(db: Path, destino: Path, secreto: str) -> dict:
    """Respalda, cifra, firma y poda. Devuelve el resumen para mostrar y probar."""
    if not secreto:
        raise ValueError("sin clave: configura BACKUP_KEY o escríbela en consola")
    destino.mkdir(parents=True, exist_ok=True)
    ahora = datetime.now(GUAYAQUIL).strftime("%Y%m%d_%H%M")
    base = destino / f"branch_{ahora}.sqlite"
    copiar_consistente(db, base)
    blob = cifrar(base.read_bytes(), secreto)
    base.unlink()
    enc = destino / (base.name + ".enc")
    enc.write_bytes(blob)
    digest = sha256_archivo(enc)
    (destino / (enc.name + ".sha256")).write_text(digest + "\n", encoding="utf-8")
    conn = sqlite3.connect(str(db), timeout=15)
    try:
        n_tablas = conteos(conn)
    finally:
        conn.close()
    poda = podar(destino)
    return {"archivo": str(enc), "sha256": digest, "tablas": n_tablas,
            "conservadas": poda["conservadas"], "borradas": poda["borradas"]}


def main() -> None:
    ap = argparse.ArgumentParser(description="Copia de seguridad cifrada de la base.")
    ap.add_argument("--db", default=str(settings.db_path))
    ap.add_argument("--dest", default=str(ROOT / "data" / "backups"))
    ap.add_argument("--clave", default="")
    args = ap.parse_args()
    secreto = args.clave or settings.backup_key
    if not secreto:
        secreto = getpass.getpass("Clave para cifrar la copia: ")
    res = hacer_backup(Path(args.db), Path(args.dest), secreto)
    print("respaldo: " + res["archivo"])
    print("sha256: " + res["sha256"])
    for tabla, n in res["tablas"].items():
        print(f"tabla {tabla}: {n} filas")
    for b in res["borradas"]:
        print("podada: " + b)
    print("conservadas: " + str(len(res["conservadas"])))


if __name__ == "__main__":
    main()
