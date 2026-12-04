"""Comprueba que los datos sinteticos cumplen el contrato y las reglas, mes a mes (upsert).

Usa el borrador app/contracts.py. Si algo falla aqui, el defecto esta en los datos de prueba o en el contrato.
Uso: python tools/verify_test_data.py
"""
import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from app.contracts import load_contracts, validate_rows  # noqa: E402
from audit_data import PK, TABLES, load  # noqa: E402

SYN = ROOT / "data" / "synthetic" / "mensual"


def read_syn(path):
    with open(path, encoding="utf-8", newline="") as fh:
        rd = csv.reader(fh)
        head = next(rd)
        return [(i, dict(zip(head, r))) for i, r in enumerate(rd, start=2)]


def main():
    contracts = load_contracts()
    state = {}  # tabla -> {pk: fila}
    ids = {}
    for t in TABLES:
        _, rows, _ = load(t)
        state[t] = {r[PK[t]]: r for _, r in rows}
    with open(ROOT / "data" / "raw" / "personal_baja.csv", encoding="utf-8", newline="") as fh:
        head = next(csv.reader(open(ROOT / "data" / "raw" / "asistencia_personal.csv", encoding="utf-8", newline="")))
        for r in csv.reader(fh):
            if len(r) == len(head):
                d = dict(zip(head, r))
                state["asistencia_personal"][d["id_asistencia"]] = d
    for t in TABLES:
        ids[t] = {int(k) for k in state[t]}
    problems = 0
    for folder in sorted(SYN.iterdir()):
        tot = Counter()
        for f in sorted(folder.glob("*.csv")):
            t = f.stem
            rows = read_syn(f)
            clean, errors, warnings = validate_rows(t, rows, ids)
            kinds = Counter(w["code"] for w in warnings)
            tot[t] = len(rows)
            if errors:
                problems += len(errors)
                print(f"[ERROR] {folder.name}/{t}: {len(errors)} errores. Ej: {errors[:2]}")
            bad_w = {k: v for k, v in kinds.items() if k in ("RULE_MISMATCH", "FORMULA_LIKE")}
            if bad_w:
                problems += sum(bad_w.values())
                print(f"[AVISO] {folder.name}/{t}: {bad_w} Ej: {[w for w in warnings if w['code'] in bad_w][:2]}")
            for r in clean:
                state[t][str(r[contracts[t]["primary_key"]])] = r
                ids[t].add(int(r[contracts[t]["primary_key"]]))
        print(f"{folder.name}: " + ", ".join(f"{k}={v}" for k, v in sorted(tot.items())))
    print("\nFilas finales por tabla:", {t: len(state[t]) for t in TABLES})
    print("PROBLEMAS:", problems)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
