"""Convierte data/raw/modelado estrella/Catálogo de KPIs.md en app/kpi_catalog.json.

Uso:  python tools/make_kpi_catalog.py
Una prueba compara los conteos con el resumen del catálogo (158, 102, 53, 3).
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MD = ROOT / "data" / "modelado estrella" / "Catálogo de KPIs.md"
OUT = ROOT / "app" / "kpi_catalog.json"
# ruta con el nombre real (tildes y mayusculas)
CANDIDATAS = [ROOT / "data" / "raw" / "modelado estrella" / "Catálogo de KPIs.md", MD]

FAMILIAS = {"A": "Financieros", "B": "Comerciales", "C": "Clientes y calidad",
            "D": "Operativos", "E": "Utilidades", "F": "Activos", "G": "Compras",
            "H": "RRHH y nómina", "I": "Tiempo y asistencia", "J": "Cumplimiento"}


def halla_md() -> Path:
    for p in CANDIDATAS:
        if p.exists():
            return p
    raise FileNotFoundError("no se encuentra el Catálogo de KPIs.md")


def main() -> None:
    md = halla_md()
    texto = md.read_text(encoding="utf-8")
    actual = None
    kpis = []
    for linea in texto.splitlines():
        m = re.match(r"^# ([A-J])\.\s*(.+?)\s*\((\d+)\)\s*$", linea.strip())
        if m:
            actual = m.group(1)
            continue
        m = re.match(r"^\|\s*(\d+)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|$", linea.strip())
        if m and actual:
            numero, nombre, formula, fuente, estado_raw = (m.group(1).strip(), m.group(2).strip(),
                                                          m.group(3).strip(), m.group(4).strip(), m.group(5).strip())
            estado = "listo" if "✅" in estado_raw else ("etl" if "🟡" in estado_raw else "falta_dato")
            kpis.append({"id": int(numero), "familia": actual,
                         "familia_nombre": FAMILIAS.get(actual, actual),
                         "nombre": nombre, "formula": formula, "tablas": fuente, "estado": estado})
    por_fam: dict[str, dict[str, int]] = {}
    for k in kpis:
        f = por_fam.setdefault(k["familia"], {"kpis": 0, "listos": 0, "etl": 0, "falta": 0})
        f["kpis"] += 1
        f[{"listo": "listos", "etl": "etl", "falta_dato": "falta"}[k["estado"]]] += 1
    resumen = {"total": len(kpis), "listos": sum(1 for k in kpis if k["estado"] == "listo"),
               "etl": sum(1 for k in kpis if k["estado"] == "etl"),
               "falta": sum(1 for k in kpis if k["estado"] == "falta_dato"), "por_familia": por_fam}
    OUT.write_text(json.dumps({"kpis": kpis, "resumen": resumen}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK: {len(kpis)} KPIs -> {OUT}")
    print(json.dumps(resumen["por_familia"], ensure_ascii=False))


if __name__ == "__main__":
    main()
