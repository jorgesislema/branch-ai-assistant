"""Examen del chat con IA real (opcional).

Uso:
  python tools/eval_chat.py            (usa IA falsa interna: solo revisa rutas)
  python tools/eval_chat.py --real     (exige AI_ENABLED=true y modelo registrado; da porcentaje de aciertos)

Con IA real guarda {fecha, modelo, aciertos, total} en data/eval_chat.json. Meta: 80% o mas.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.db import connect, init_schema  # noqa: E402


def _cliente():
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app, raise_server_exceptions=False)


def _login(c, usuario="admin", clave=None):
    from app.security import hash_clave  # noqa
    r = c.post("/api/login", json={"username": usuario, "password": clave or ""})
    assert r.status_code == 200, r.text[:200]
    return r.json()["csrf"]


def _asegura_admin(conn):
    from app.security import hash_clave
    if not conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                     ("admin", hash_clave("ClaveAdmin123456"), "admin", 1))
        conn.commit()
    if not conn.execute("SELECT COUNT(*) FROM users WHERE username='evaluador'").fetchone()[0]:
        conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed) VALUES (?,?,?,?)",
                     ("evaluador", hash_clave("ClaveEvaluador123"), "admin", 1))
        conn.commit()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", action="store_true", help="usa la IA real configurada en .env")
    args = ap.parse_args()
    if args.real and not settings.ai_enabled:
        print("Activa AI_ENABLED=true en .env para el examen con IA real")
        sys.exit(2)
    if args.real:
        print(f"Examen con IA real: modelo={settings.ai_model}")
    conn = connect(settings.db_path)
    init_schema(conn)
    _asegura_admin(conn)
    conn.close()
    casos = json.loads((ROOT / "tests" / "chat_eval.json").read_text(encoding="utf-8"))
    c = _cliente()
    csrf = _login(c, "evaluador", "ClaveEvaluador123")
    ok = tot = 0
    fallos = []
    for e in casos:
        tot += 1
        r = c.post("/api/chat", json={"pregunta": e["pregunta"], "pantalla": "examen",
                                     "filtros": {}, "kpis_visibles": e.get("kpis", {}) or {}},
                   headers={"X-CSRF-Token": csrf})
        j = r.json()
        bien = j.get("ruta") == e["ruta"]
        if bien and e["ruta"] == "basedatos" and args.real:
            bien = bool(j.get("sql")) and bool(j.get("filas") is not None)
        if bien:
            ok += 1
        else:
            fallos.append((e["id"], e["ruta"], j.get("ruta")))
    pct = round(100 * ok / tot, 1) if tot else 0
    print(f"Aciertos: {ok}/{tot} = {pct}%")
    for f in fallos:
        print("  falla:", f)
    if args.real:
        sal = ROOT / "data" / "eval_chat.json"
        hist = json.loads(sal.read_text(encoding="utf-8")) if sal.exists() else []
        hist.append({"fecha": datetime.now(timezone.utc).isoformat(), "modelo": settings.ai_model,
                     "aciertos": ok, "total": tot, "pct": pct})
        sal.write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")
        print("Meta 80%:", "OK" if pct >= 80 else "NO ALCANZADA")
        sys.exit(0 if pct >= 80 else 1)
    else:
        sys.exit(0 if pct >= 80 else 1)


if __name__ == "__main__":
    main()
