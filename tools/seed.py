"""Carga inicial: lee data/raw, valida y guarda en data/branch.db.

Filas con error van a data/quarantine/<tabla>.csv con el motivo (modo CUARENTENA,
solo para esta carga inicial). Las demas se cargan igual.

Uso:
  python tools/seed.py                 (solo datos reales)
  python tools/seed.py --synthetic     (reales + 13 paquetes mensuales de prueba)
  python tools/seed.py --db OTRA.db    (base distinta, para pruebas)
"""
import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.contracts import load_contracts, validate_rows  # noqa: E402
from app.db import connect, init_schema, table_order  # noqa: E402
from app.etl_load import load_table  # noqa: E402
from app.etl_reader import read_upload  # noqa: E402

RAW = ROOT / "data" / "raw"
SYN_MENSUAL = ROOT / "data" / "synthetic" / "mensual"
QUAR = ROOT / "data" / "quarantine"


def _ids_de(conn, contratos) -> dict[str, set]:
    ids: dict[str, set] = {t: set() for t in contratos}
    for t in contratos:
        pk = contratos[t]["primary_key"]
        try:
            filas = conn.execute(f'SELECT "{pk}" FROM "{t}"').fetchall()
        except Exception:
            continue
        for (v,) in filas:
            if v is not None:
                ids[t].add(v)
    return ids


def _a_cuarentena(tabla: str, headers: list[str], malas: list[tuple[dict, str]], quar_dir: Path) -> int:
    """Guarda filas rechazadas con su motivo. Devuelve cuantas guardo."""
    if not malas:
        return 0
    quar_dir.mkdir(parents=True, exist_ok=True)
    destino = quar_dir / f"{tabla}.csv"
    with open(destino, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=headers + ["_motivo"])
        w.writeheader()
        for cruda, motivo in malas:
            w.writerow({h: cruda.get(h, "") for h in headers} | {"_motivo": motivo})
    return len(malas)


def cargar_base(conn, raw_dir: Path = RAW, quar_dir: Path = QUAR) -> dict:
    """Carga los 12 CSV reales en orden de dependencias. Devuelve resumen por tabla."""
    contratos = load_contracts()
    resumen: dict[str, dict] = {}
    # lee asistencia aparte para unir personal_baja (sin titulos)
    datos: dict[str, tuple] = {}
    for t in table_order():
        if t == "asistencia_personal":
            continue
        if not (raw_dir / f"{t}.csv").exists():
            continue  # p. ej. presupuesto_mensual: lo carga el usuario, no viene en raw
        data = (raw_dir / f"{t}.csv").read_bytes()
        tabla, filas, err_arch, avisos = read_upload(f"{t}.csv", data)
        assert tabla == t, f"tabla {tabla} != {t}: {err_arch}"
        datos[t] = (filas, err_arch, avisos)
    data = (raw_dir / "asistencia_personal.csv").read_bytes()
    tabla, filas, err_arch, avisos = read_upload("asistencia_personal.csv", data)
    with open(raw_dir / "asistencia_personal.csv", encoding="utf-8", newline="") as fh:
        head = next(csv.reader(fh))
    with open(raw_dir / "personal_baja.csv", encoding="utf-8", newline="") as fh:
        extra = [(900 + i, dict(zip(head, r))) for i, r in enumerate(csv.reader(fh), start=2) if len(r) == len(head)]
    datos["asistencia_personal"] = (filas + extra, err_arch, avisos)
    for t in table_order():
        if t not in datos:
            continue  # sin CSV en raw (lo carga el usuario)
        filas, err_arch, avisos = datos[t]
        assert not err_arch, f"{t}: {err_arch}"
        ids = _ids_de(conn, contratos)
        clean, errores, avisos2 = validate_rows(t, filas, ids)
        todos_avisos = list(avisos) + avisos2
        # cuarentena: filas con error, con motivo legible
        por_fila: dict[int, list[str]] = {}
        for e in errores:
            por_fila.setdefault(e["row"], []).append(f'{e["column"]}:{e["code"]}')
        crudas = {n: r for n, r in filas}
        headers = [c["name"] for c in contratos[t]["columns"]]
        malas = [({"k": 0} | {h: crudas[n].get(h, "") for h in headers}, ";".join(por_fila[n]))
                 for n in sorted(por_fila) if n in crudas]
        # quita la clave temporal
        malas_limpias = [({h: m[0].get(h, "") for h in headers}, m[1]) for m in malas]
        n_quar = _a_cuarentena(t, headers, malas_limpias, quar_dir)
        n_rep = sum(1 for a in todos_avisos if a["code"] == "REPAIRED")
        load_table(conn, t, clean, mode="append")
        resumen[t] = {"leidas": len(filas), "cargadas": len(clean),
                      "cuarentena": n_quar, "avisos": len(todos_avisos), "repaired": n_rep}
        print(f"{t:24s} leidas={len(filas):5d} cargadas={len(clean):5d} "
              f"cuarentena={n_quar:3d} avisos={len(todos_avisos):3d} (repaired={n_rep})")
    conn.execute("CREATE TABLE IF NOT EXISTS _meta(clave TEXT PRIMARY KEY, valor TEXT)")
    conn.execute("INSERT OR REPLACE INTO _meta(clave, valor) VALUES ('test_data','0')")
    conn.commit()
    return resumen


def aplicar_synthetic(conn, syn_dir: Path = SYN_MENSUAL) -> dict:
    """Aplica los 13 paquetes mensuales en orden, modo upsert."""
    contratos = load_contracts()
    resumen: dict[str, int] = {}
    for carpeta in sorted(syn_dir.iterdir()):
        if not carpeta.is_dir():
            continue
        for f in sorted(carpeta.glob("*.csv")):
            t = f.stem
            tabla, filas, err_arch, _ = read_upload(f.name, f.read_bytes())
            assert not err_arch, f"{carpeta.name}/{f.name}: {err_arch}"
            ids = _ids_de(conn, contratos)
            clean, errores, avisos = validate_rows(tabla, filas, ids)
            assert not errores, f"{carpeta.name}/{f.name}: {errores[:2]}"
            mal = [w for w in avisos if w["code"] in ("RULE_MISMATCH", "FORMULA_LIKE")]
            assert not mal, f"{carpeta.name}/{f.name}: {mal[:2]}"
            load_table(conn, tabla, clean, mode="upsert")
            resumen[carpeta.name] = resumen.get(carpeta.name, 0) + len(clean)
    conn.execute("CREATE TABLE IF NOT EXISTS _meta(clave TEXT PRIMARY KEY, valor TEXT)")
    conn.execute("INSERT OR REPLACE INTO _meta(clave, valor) VALUES ('test_data','1')")
    conn.commit()
    return resumen


def main() -> None:
    ap = argparse.ArgumentParser(description="Carga inicial de Branch AI Assistant")
    ap.add_argument("--synthetic", action="store_true", help="ademas aplica data/synthetic/mensual")
    ap.add_argument("--db", default=str(settings.db_path), help="ruta de la base SQLite")
    args = ap.parse_args()
    db_path = Path(args.db)
    if db_path.exists():
        db_path.unlink()
    for suf in ("-wal", "-shm", "-journal"):
        p = Path(str(db_path) + suf)
        if p.exists():
            p.unlink()
    conn = connect(db_path)
    init_schema(conn)
    print("== base ==")
    cargar_base(conn)
    if args.synthetic:
        print("== synthetic ==")
        por_mes = aplicar_synthetic(conn)
        for m, n in sorted(por_mes.items()):
            print(f"{m}: {n} filas")
    n = {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in load_contracts()}
    print("== conteos ==")
    for t, c in n.items():
        print(f"  {t:24s} {c}")
    conn.close()
    print(f"OK: {db_path}")


if __name__ == "__main__":
    main()
