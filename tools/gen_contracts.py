"""Genera app/contracts.json a partir de los CSV de ejemplo en data/raw.

Los contratos son archivos de datos que se revisan y se versionan.
Despues de generarlos, un humano puede ajustarlos a mano.
Uso:  python tools/gen_contracts.py
"""
import csv
import json
import re
from pathlib import Path

import pandas as pd
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_data import load  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "app" / "contracts.json"

# Archivos que son tablas. precios_servicios.csv es un resumen derivado: no se carga.
TABLES = [
    "empresas", "sucursales", "servicios", "sucursal_servicio", "empleados",
    "facturacion_clientes", "compras_insumos", "servicios_basicos",
    "eventos_mantenimiento", "inventario_equipos", "quejas_reclamos",
    "asistencia_personal",
]
PK = {
    "empresas": "id_empresa", "sucursales": "id_sucursal", "servicios": "id_servicio",
    "sucursal_servicio": "id_sucursal_servicio", "empleados": "id_empleado",
    "facturacion_clientes": "id_factura", "compras_insumos": "id_compra",
    "servicios_basicos": "id_registro", "eventos_mantenimiento": "id_evento",
    "inventario_equipos": "id_equipo", "quejas_reclamos": "id_reclamo",
    "asistencia_personal": "id_asistencia",
}
FK = {
    "id_empresa": "empresas", "id_sucursal": "sucursales", "id_servicio": "servicios",
    "id_empleado": "empleados", "id_evento": "eventos_mantenimiento",
    "vendedor_id": "empleados", "empleado_responsable": "empleados",
}
# Clasificacion de datos por nombre de columna
RESTRICTED = {"cedula", "salario_base", "cliente_ruc", "email", "telefono",
              "cliente_contacto", "nombre_completo", "justificacion", "whatsapp"}
CONFIDENTIAL = {"cliente_nombre", "precio_unitario", "subtotal", "iva", "total",
                "monto_total", "costo_total", "costo_mano_obra", "costo_materiales",
                "costo_compra", "costo_compensacion", "direccion", "latitud", "longitud"}
ENUM_COLS = {"estado", "gravedad", "tipo_jornada", "dia_semana", "metodo_pago",
             "canal_recepcion", "tipo_reclamo", "categoria", "tipo_servicio",
             "tipo_equipo", "tipo_contrato", "departamento", "disponibilidad",
             "unidad", "tipo_evento", "cubrimiento_seguro"}

OPTIONAL = [("servicios_basicos", "fecha_pago")]

DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}(:\d{2})?$")
TIME = re.compile(r"^\d{2}:\d{2}$")

# Nombres que casi siempre son documentos o codigos, nunca cantidades.
ID_NOMBRES = ("cedula", "ruc", "identificacion", "telefono", "codigo", "numero", "serie")


def infer(series: pd.Series, col: str = "") -> str:
    vals = [v for v in series if v != ""]
    if not vals:
        return "text"
    if all(re.fullmatch(r"-?\d+", v) for v in vals):
        # Todo digitos: puede ser un documento (cedula, RUC) y no una cantidad.
        # Es id_text si alguna fila tiene un cero inicial de verdad (largo>1 que
        # empieza con 0; un simple 0/1 de activo/inactivo no cuenta), si el
        # nombre lo sugiere, o si todos los valores tienen el mismo largo de
        # 10 o mas (largos fijos de documentos).
        largos = {len(v.lstrip("-")) for v in vals}
        if (any(len(v) > 1 and v.startswith("0") for v in vals)
                or any(k in col for k in ID_NOMBRES)
                or (len(largos) == 1 and next(iter(largos)) >= 10)):
            return "id_text"
        return "integer"
    if all(re.fullmatch(r"-?\d+(\.\d+)?", v) for v in vals):
        return "number"
    if all(DATE.match(v) for v in vals):
        return "date"
    if all(DATETIME.match(v) for v in vals):
        return "datetime"
    if all(TIME.match(v) for v in vals):
        return "time"
    return "text"


def main() -> None:
    contracts = {}
    # presupuesto_mensual no tiene CSV en data/raw (lo carga el usuario): se conserva
    try:
        viejo = json.loads(OUT.read_text(encoding="utf-8"))
        if "presupuesto_mensual" in viejo:
            contracts["presupuesto_mensual"] = viejo["presupuesto_mensual"]
    except (FileNotFoundError, ValueError):
        pass
    for name in TABLES:
        # lector con reparaciones (el mismo criterio que el auditor) para no perder valores de filas reparadas
        head, good, _ = load(name)
        df = pd.DataFrame([r for _, r in good], columns=head)
        if name == "asistencia_personal":
            with open(RAW / "personal_baja.csv", encoding="utf-8", newline="") as fh:
                extra = [dict(zip(head, r)) for r in csv.reader(fh) if len(r) == len(head)]
            df = pd.concat([df, pd.DataFrame(extra, columns=head)], ignore_index=True)
        cols = []
        for c in df.columns:
            s = df[c].str.strip()
            tipo = infer(s, c)
            col = {"name": c, "type": tipo, "required": bool((s != "").all())}
            if tipo == "id_text":
                # largo fijo del documento (10 cedula, 13 RUC); con ceros a la
                # izquierda si hiciera falta al migrar bases viejas
                col["largo"] = int(max(len(v) for v in s if v != ""))
            if c == PK[name]:
                col["primary_key"] = True
                col["required"] = True
            if c in FK and FK[c] != name:
                col["references"] = FK[c]
            if c in ENUM_COLS and s.nunique() <= 15 and len(s) >= 8:
                col["allowed"] = sorted(v for v in s.unique() if v != "")
            col["classification"] = (
                "restricted" if c in RESTRICTED else
                "confidential" if c in CONFIDENTIAL else "internal")
            if c in RESTRICTED:
                col["pii"] = True
            if col["type"] in ("integer", "number") and c.startswith(("cantidad", "horas", "costo", "monto", "precio", "total", "subtotal")):
                col["min"] = 0
            cols.append(col)
        contracts[name] = {"primary_key": PK[name], "columns": cols}
    # personal_baja.csv no tiene fila de titulos: son filas de asistencia (ids 71+)
    # Columnas que pueden venir vacias aunque en las filas bien formadas siempre vengan llenas
    for tbl, col in OPTIONAL:
        for c in contracts[tbl]["columns"]:
            if c["name"] == col:
                c["required"] = False
    contracts["servicios"]["overflow_column"] = "descripcion"  # comas sin comillas en la descripcion
    contracts["asistencia_personal"]["headerless_sources"] = ["personal_baja.csv"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(contracts, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK: {len(contracts)} contratos -> {OUT}")


if __name__ == "__main__":
    main()
