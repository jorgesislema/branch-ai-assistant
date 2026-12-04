"""Retencion: lista lo que supero los dias de retencion. No borra salvo --delete con confirmacion de admin.

Uso:
  python tools/retention.py            (lista pendientes)
  python tools/retention.py --delete --confirm <admin>   (borra originales y cuarentena vencidos, queda en bitacora)
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.audit import registra  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import connect  # noqa: E402
from app.governance_routes import gobierno  # noqa: E402


def pendientes(conn) -> list[dict]:
    """Entradas de upload_log y archivos que superaron su retencion."""
    gov = gobierno()["tablas"]
    ahora = datetime.now(timezone.utc)
    salida: list[dict] = []
    try:
        filas = conn.execute("SELECT id, ts, table_name, filename, sha256 FROM upload_log WHERE status='ok'").fetchall()
    except Exception:
        return []
    for r in filas:
        dias = gov.get(r["table_name"], {}).get("retencion_dias", 730)
        try:
            f = datetime.fromisoformat(r["ts"])
            if f.tzinfo is None:
                f = f.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            continue
        if (ahora - f).days > dias:
            ruta = Path(settings.upload_dir) / f'{r["sha256"]}{Path(r["filename"]).suffix.lower()}'
            salida.append({"tipo": "subida", "tabla": r["table_name"], "archivo": r["filename"],
                           "fecha": r["ts"], "existe": ruta.exists(), "ruta": str(ruta)})
    quar = ROOT / "data" / "quarantine"
    if quar.exists():
        for f in quar.glob("*.csv"):
            dias = gov.get(f.stem, {}).get("retencion_dias", 730)
            edad = (ahora - datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc)).days
            if edad > dias:
                salida.append({"tipo": "cuarentena", "tabla": f.stem, "archivo": f.name,
                               "fecha": str(edad) + " dias", "existe": True, "ruta": str(f)})
    try:
        aud = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
        vieja = conn.execute("SELECT MIN(ts) FROM audit_log").fetchone()[0]
        if vieja:
            f = datetime.fromisoformat(vieja)
            if f.tzinfo is None:
                f = f.replace(tzinfo=timezone.utc)
            if (ahora - f).days > settings.audit_retention_days:
                salida.append({"tipo": "bitacora", "tabla": "audit_log", "archivo": f"{aud} filas",
                               "fecha": vieja, "existe": True, "ruta": "audit_log"})
    except Exception:
        pass
    return salida


def main() -> None:
    ap = argparse.ArgumentParser(description="Lista o borra datos vencidos por retencion")
    ap.add_argument("--delete", action="store_true")
    ap.add_argument("--confirm", default="")
    args = ap.parse_args()
    conn = connect(settings.db_path)
    items = pendientes(conn)
    print(json.dumps(items, ensure_ascii=False, indent=1))
    if not args.delete:
        return
    fila = conn.execute("SELECT role FROM users WHERE username=? AND active=1", (args.confirm,)).fetchone()
    if not fila or fila["role"] != "admin":
        print("El borrado exige --confirm con un usuario admin activo")
        sys.exit(2)
    n = 0
    for it in items:
        if it["tipo"] in ("subida", "cuarentena") and it["existe"] and it["tipo"] != "bitacora":
            p = Path(it["ruta"])
            if p.is_file():
                p.unlink()
                n += 1
    registra(conn, args.confirm, "borrado_retencion", "", f"archivos={n}", "")
    print(f"Borrados: {n}")


if __name__ == "__main__":
    main()
