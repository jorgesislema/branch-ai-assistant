"""Examen del chat (Tarea CH6): con IA falsa revisa ruta y SQL; con IA real mide.

Uso falso (suite normal):
  python tools/eval_chat.py
Uso real (lento, solo si el usuario lo pide y AI_ENABLED=true):
  python tools/eval_chat.py --real
Guarda docs/eval_chat_<fecha>.md con modelo y version del prompt.
"""
import json
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

EVAL = json.loads((ROOT / "tests" / "chat_eval.json").read_text(encoding="utf-8"))


def corre_falso() -> dict:
    """Recorre el examen con IA falsa mediante el TestClient (sin red)."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.config import settings
    c = TestClient(app, raise_server_exceptions=False)
    # Sin secretos en codigo: usa el admin configurado en .env.
    # En CI sin base creada el login falla y se informa sin reintentar con claves.
    r = c.post("/api/login", json={"username": settings.admin_user, "password": settings.admin_password})
    # En despliegues sin admin creado, usa el flujo de pruebas via base temporal.
    if r.status_code != 200:
        return {"error": "sin login en esta base"}
    csrf = r.json()["csrf"]
    filas = []
    for e in EVAL:
        cuerpo = {"pregunta": e["pregunta"], "pantalla": "examen", "filtros": {},
                  "kpis_visibles": e.get("kpis", {}) or {}, "idioma": "es"}
        if e.get("anterior"):
            cuerpo["historial"] = [{"pregunta": e["anterior"], "respuesta": ""}]
        t0 = time.time()
        r = c.post("/api/chat", json=cuerpo, headers={"X-CSRF-Token": csrf})
        dt = time.time() - t0
        j = r.json() if r.status_code == 200 else {}
        ok = j.get("ruta") == e["ruta"]
        filas.append({"id": e["id"], "ruta_ok": ok, "ruta": j.get("ruta"),
                      "esperada": e["ruta"], "sql": bool(j.get("sql")), "seg": round(dt, 2)})
    total = len(filas)
    ok_n = sum(1 for f in filas if f["ruta_ok"])
    return {"total": total, "aciertos": ok_n, "pct": round(100 * ok_n / total, 1) if total else 0,
            "filas": filas}


def main() -> None:
    real = "--real" in sys.argv
    if not real:
        res = corre_falso()
        if "error" in res:
            print(f"Examen con IA falsa no corre en esta base: {res['error']} (usa pytest tests/test_chat.py::test_examen_40_con_ia_falsa)")
            return
        for f in res.get("filas", []):
            if not f["ruta_ok"]:
                print(f"  id {f['id']}: ruta {f['ruta']} != {f['esperada']}")
        print(f"Examen con IA falsa: {res.get('aciertos')}/{res.get('total')} ({res.get('pct')}%)")
        return
    # Real: solo con AI_ENABLED=true.
    from app.config import settings
    assert settings.ai_enabled, "AI_ENABLED debe ser true para --real"
    from fastapi.testclient import TestClient
    from app.main import app
    from app.chat_routes import prompt_actual
    ver, _ = prompt_actual()
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/login", json={"username": settings.admin_user, "password": settings.admin_password})
    assert r.status_code == 200, "login real fallido"
    csrf = r.json()["csrf"]
    tiempos: dict = {}
    llamadas0 = {}
    por_tipo: dict = {}
    conn_info = []
    import sqlite3
    for e in EVAL:
        cuerpo = {"pregunta": e["pregunta"], "pantalla": "examen", "filtros": {},
                  "kpis_visibles": e.get("kpis", {}) or {}, "idioma": "es"}
        if e.get("anterior"):
            cuerpo["historial"] = [{"pregunta": e["anterior"], "respuesta": ""}]
        t0 = time.time()
        r = c.post("/api/chat", json=cuerpo, headers={"X-CSRF-Token": csrf})
        dt = time.time() - t0
        j = r.json() if r.status_code == 200 else {}
        tipo = e.get("tema", "?")
        por_tipo.setdefault(tipo, []).append(j.get("ruta") == e["ruta"])
        tiempos.setdefault("t", []).append(dt)
        conn_info.append((e["id"], e.get("tema"), e["ruta"], j.get("ruta"), round(dt, 2),
                          (j.get("texto") or "")[:120]))
    lineas = [f"# Examen del chat {date.today().isoformat()}",
              f"Modelo: {settings.ai_model} prompt: {ver}",
              "",
              "| tipo | aciertos | total |",
              "| --- | --- | --- |"]
    tot_ok = tot = 0
    for t, v in por_tipo.items():
        lineas.append(f"| {t} | {sum(v)} | {len(v)} |")
        tot_ok += sum(v)
        tot += len(v)
    media = sum(tiempos["t"]) / len(tiempos["t"]) if tiempos.get("t") else 0
    lineas += ["", f"Total: {tot_ok}/{tot} ({round(100*tot_ok/tot,1) if tot else 0}%)",
               f"Tiempo medio: {round(media,2)} s"]
    for row in conn_info:
        lineas.append(f"- {row}")
    out = ROOT / f"docs/eval_chat_{date.today().isoformat()}.md"
    out.write_text("\n".join(lineas), encoding="utf-8")
    print("\n".join(lineas[:12]))


if __name__ == "__main__":
    main()
