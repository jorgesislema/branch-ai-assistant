"""Pruebas de la Tarea 02: contratos y lector de archivos."""
import csv
import io
import json
from pathlib import Path

import openpyxl

from app.contracts import load_contracts, validate_rows
from app.db import table_order
from app.etl_reader import read_upload

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
SYN = ROOT / "data" / "synthetic"
MALOS = SYN / "malos"


def _ids_en_orden(fuente: dict) -> dict[str, set]:
    """Acumula ids tipados en orden de dependencias para llaves foraneas."""
    contratos = load_contracts()
    ids: dict[str, set] = {t: set() for t in contratos}
    for t in table_order():
        pk = contratos[t]["primary_key"]
        tipo = next(c["type"] for c in contratos[t]["columns"] if c["name"] == pk)
        for r in fuente.get(t, []):
            v = r[pk]
            if v is None:
                continue
            ids[t].add(int(v) if tipo == "integer" else v)
    return ids


def _leer_raw() -> tuple[dict, dict, dict]:
    """Lee los 12 CSV reales con el lector del programa. Devuelve (fuente, reparados, errores_archivo)."""
    contratos = load_contracts()
    fuente: dict[str, list] = {}
    rep: dict[str, int] = {}
    for t in contratos:
        if t == "asistencia_personal":
            continue
        if not (RAW / f"{t}.csv").exists():
            continue  # lo carga el usuario (presupuesto_mensual)
        data = (RAW / f"{t}.csv").read_bytes()
        tabla, filas, err_arch, avisos = read_upload(f"{t}.csv", data)
        assert tabla == t, f"tabla detectada {tabla} != {t}"
        assert not err_arch, f"{t}: {err_arch}"
        rep[t] = sum(1 for a in avisos if a["code"] == "REPAIRED")
        ids = _ids_en_orden(fuente)
        clean, errores, _ = validate_rows(t, filas, ids)
        assert not errores, f"{t}: {errores[:2]}"
        fuente[t] = clean
    # asistencia + personal_baja (sin titulos)
    data = (RAW / "asistencia_personal.csv").read_bytes()
    tabla, filas, err_arch, avisos = read_upload("asistencia_personal.csv", data)
    assert tabla == "asistencia_personal" and not err_arch
    rep["asistencia_personal"] = sum(1 for a in avisos if a["code"] == "REPAIRED")
    with open(RAW / "asistencia_personal.csv", encoding="utf-8", newline="") as fh:
        head = next(csv.reader(fh))
    with open(RAW / "personal_baja.csv", encoding="utf-8", newline="") as fh:
        extra = [(1000 + i, dict(zip(head, r))) for i, r in enumerate(csv.reader(fh)) if len(r) == len(head)]
    filas_todas = filas + extra
    ids = _ids_en_orden(fuente)
    clean, errores, _ = validate_rows("asistencia_personal", filas_todas, ids)
    fuente["asistencia_personal"] = clean
    return fuente, rep, {"asistencia_errores": errores}


def test_raw_cada_csv():
    fuente, rep, extra = _leer_raw()
    assert rep["servicios"] == 2
    assert rep["servicios_basicos"] == 12
    for t in ("empresas", "sucursales", "sucursal_servicio", "empleados", "facturacion_clientes",
              "compras_insumos", "servicios_basicos", "eventos_mantenimiento",
              "inventario_equipos", "quejas_reclamos"):
        assert rep.get(t, 0) == 0 or t in ("servicios", "servicios_basicos")
    dup = [e for e in extra["asistencia_errores"] if e["code"] == "DUPLICATE_PK"]
    assert len(extra["asistencia_errores"]) == 1 and len(dup) == 1
    assert dup[0]["column"] == "id_asistencia"
    conteos = {"empresas": 3, "sucursales": 8, "servicios": 12, "sucursal_servicio": 32,
               "empleados": 40, "facturacion_clientes": 320, "compras_insumos": 100,
               "servicios_basicos": 54, "eventos_mantenimiento": 120, "inventario_equipos": 105,
               "quejas_reclamos": 80, "asistencia_personal": 83}
    for t, n in conteos.items():
        assert len(fuente[t]) == n, f"{t}: {len(fuente[t])} != {n}"


def test_malos_esperado():
    esperado = json.loads((MALOS / "esperado.json").read_text(encoding="utf-8"))
    fuente, _, _ = _leer_raw()
    base_ids = _ids_en_orden(fuente)
    for caso in esperado:
        data = (MALOS / caso["file"]).read_bytes()
        tabla, filas, err_arch, _ = read_upload(caso["file"], data)
        errores = list(err_arch)
        avisos: list = []
        if tabla and filas is not None and not any(e["code"] in ("UNKNOWN_TABLE", "MISSING_COLUMN", "NOT_A_SPREADSHEET") for e in err_arch):
            _, e2, w2 = validate_rows(tabla or caso["table"], filas, base_ids)
            errores += e2
            avisos += w2
        for esp in caso.get("errors", []):
            enc = [e for e in errores if e["code"] == esp["code"]
                   and (esp.get("row") is None or e.get("row") == esp["row"])
                   and (esp.get("column") is None or e.get("column") == esp["column"])]
            assert enc, f"{caso['file']}: falta error {esp}, hay {errores}"
        for esp in caso.get("warnings", []):
            enc = [a for a in avisos if a["code"] == esp["code"]
                   and (esp.get("row") is None or a.get("row") == esp["row"])
                   and (esp.get("column") is None or a.get("column") == esp.get("column") or esp.get("code") in ("RULE_MISMATCH", "IVA_TARIFA"))]
            assert enc, f"{caso['file']}: falta aviso {esp}, hay {avisos}"
        n_err_esp = len(caso.get("errors", []))
        assert len(errores) == n_err_esp, f"{caso['file']}: errores {errores} != {caso['errors']}"
        assert (len(errores) == 0) == caso["can_commit"]
    # el 09 da IVA_TARIFA
    caso9 = next(c for c in esperado if c["file"].startswith("09_"))
    assert any(w.get("code") == "IVA_TARIFA" for w in caso9["warnings"])


def test_mensual_upsert_sin_errores():
    fuente, _, _ = _leer_raw()
    estado = {t: list(r) for t, r in fuente.items()}
    for carpeta in sorted((SYN / "mensual").iterdir()):
        for f in sorted(carpeta.glob("*.csv")):
            tabla, filas, err_arch, _ = read_upload(f.name, f.read_bytes())
            assert not err_arch, f"{carpeta.name}/{f.name}: {err_arch}"
            ids = _ids_en_orden(estado)
            clean, errores, avisos = validate_rows(tabla, filas, ids)
            assert not errores, f"{carpeta.name}/{f.name}: {errores[:2]}"
            mal = [w for w in avisos if w["code"] in ("RULE_MISMATCH", "FORMULA_LIKE")]
            assert not mal, f"{carpeta.name}/{f.name}: {mal[:2]}"
            pk = load_contracts()[tabla]["primary_key"]
            por_pk = {r[pk]: r for r in estado.get(tabla, [])}
            for r in clean:
                por_pk[r[pk]] = r
            estado[tabla] = list(por_pk.values())
    assert len(estado["facturacion_clientes"]) == 521
    assert len(estado["asistencia_personal"]) == 11363


def test_excel_fecha_mala_orden_formula_y_errores():
    # fecha mala: fila 3, columna fecha_emision
    data = (MALOS / "18_excel_fecha_texto.xlsx").read_bytes()
    tabla, filas, err_arch, _ = read_upload("18_excel_fecha_texto.xlsx", data)
    assert tabla == "facturacion_clientes" and not err_arch
    fuente, _, _ = _leer_raw()
    _, errores, _ = validate_rows(tabla, filas, _ids_en_orden(fuente))
    assert any(e["row"] == 3 and e["column"] == "fecha_emision" and e["code"] == "BAD_TYPE" for e in errores)
    # otro orden se detecta
    data = (MALOS / "11_columnas_en_otro_orden.csv").read_bytes()
    tabla, filas, err_arch, _ = read_upload("11_columnas_en_otro_orden.csv", data)
    assert tabla == "facturacion_clientes" and not err_arch
    # xlsx con =1+1 en texto da FORMULA_LIKE
    libro = openpyxl.Workbook()
    hoja = libro.active
    contratos = load_contracts()["facturacion_clientes"]["columns"]
    hoja.append([c["name"] for c in contratos])
    fuente, _, _ = _leer_raw()
    buena = dict(fuente["facturacion_clientes"][0])
    fila = []
    for c in contratos:
        v = buena[c["name"]]
        fila.append("=1+1" if c["name"] == "cliente_nombre" else ("" if v is None else str(v)))
    hoja.append(fila)
    buf = io.BytesIO()
    libro.save(buf)
    tabla, filas2, err_arch, _ = read_upload("formula.xlsx", buf.getvalue())
    assert tabla == "facturacion_clientes"
    _, _, avisos = validate_rows(tabla, filas2, _ids_en_orden(fuente))
    assert any(a["code"] == "FORMULA_LIKE" and a["column"] == "cliente_nombre" for a in avisos)
    # telefonos no dan FORMULA_LIKE
    assert not any(a["code"] == "FORMULA_LIKE" and str(a.get("value", "")).startswith("+59") for a in avisos)
    # texto con extension xlsx
    _, _, err_arch, _ = read_upload("14_no_es_excel.xlsx", "hola mundo".encode("utf-8"))
    assert any(e["code"] == "NOT_A_SPREADSHEET" for e in err_arch)
    # sin titulos
    _, _, err_arch, _ = read_upload("15_sin_titulos.csv", (MALOS / "15_sin_titulos.csv").read_bytes())
    assert any(e["code"] == "UNKNOWN_TABLE" for e in err_arch)
    # falta columna
    _, _, err_arch, _ = read_upload("10_falta_columna.csv", (MALOS / "10_falta_columna.csv").read_bytes())
    assert any(e["code"] == "MISSING_COLUMN" and e["column"] == "cliente_ruc" for e in err_arch)
