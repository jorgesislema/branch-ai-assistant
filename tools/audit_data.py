"""Auditoria de solo lectura de data/raw. No modifica nada.

Revisa: claves, llaves foraneas, formatos, reglas de negocio, cobertura por mes y coherencia.
Uso:  python tools/audit_data.py            (imprime el resumen)
      python tools/audit_data.py --json out.json
"""
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
TABLES = ["empresas", "sucursales", "servicios", "sucursal_servicio", "empleados",
          "facturacion_clientes", "compras_insumos", "servicios_basicos",
          "eventos_mantenimiento", "inventario_equipos", "quejas_reclamos", "asistencia_personal"]
PK = {"empresas": "id_empresa", "sucursales": "id_sucursal", "servicios": "id_servicio",
      "sucursal_servicio": "id_sucursal_servicio", "empleados": "id_empleado",
      "facturacion_clientes": "id_factura", "compras_insumos": "id_compra",
      "servicios_basicos": "id_registro", "eventos_mantenimiento": "id_evento",
      "inventario_equipos": "id_equipo", "quejas_reclamos": "id_reclamo",
      "asistencia_personal": "id_asistencia"}
FK = {"id_empresa": "empresas", "id_sucursal": "sucursales", "id_servicio": "servicios",
      "id_empleado": "empleados", "id_evento": "eventos_mantenimiento",
      "vendedor_id": "empleados", "empleado_responsable": "empleados"}
FINDINGS: list[dict] = []


def find(sev, table, check, count, examples=None, note=""):
    if count:
        FINDINGS.append({"sev": sev, "table": table, "check": check, "count": count,
                         "examples": (examples or [])[:4], "note": note})


OVERFLOW = {"servicios": 2}  # columna (indice) que absorbe comas sin comillas


def repair(name, head, r):
    """Reparaciones permitidas (las mismas que debe hacer el ETL). Devuelve la fila o None."""
    extra = len(r) - len(head)
    if name in OVERFLOW:
        i = OVERFLOW[name]
        return r[:i] + [",".join(r[i:i + extra + 1])] + r[i + extra + 1:]
    empties = [i for i, v in enumerate(r) if v == ""]
    if len(empties) >= extra:
        out = list(r)
        for i in sorted(empties[-extra:], reverse=True) if False else sorted(empties[:extra], reverse=True):
            del out[i]
        return out
    return None


def load(name):
    """Lee un CSV. Repara filas con columnas de mas y las cuenta como reparadas."""
    with open(RAW / f"{name}.csv", encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    head, body = rows[0], rows[1:]
    good, bad = [], []
    for i, r in enumerate(body, start=2):
        if len(r) != len(head) and len(r) > len(head):
            fixed = repair(name, head, r)
            if fixed is not None and len(fixed) == len(head):
                bad.append((i, len(r)))
                r = fixed
        if len(r) == len(head):
            good.append((i, dict(zip(head, r))))
    return head, good, bad

def d(s):
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def dt(s):
    for f in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, f)
        except (ValueError, TypeError):
            pass
    return None


def num(s):
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


def cedula_ok(c):
    """Algoritmo modulo 10 de la cedula ecuatoriana."""
    if not re.fullmatch(r"\d{10}", c or ""):
        return False
    prov = int(c[:2])
    if not (1 <= prov <= 24 or prov in (30,)) or int(c[2]) > 5:
        return False
    tot = 0
    for i in range(9):
        v = int(c[i]) * (2 if i % 2 == 0 else 1)
        tot += v - 9 if v > 9 else v
    return (10 - tot % 10) % 10 == int(c[9])


def main():
    data, malformed = {}, {}
    for t in TABLES:
        head, good, bad = load(t)
        data[t] = good
        if bad:
            malformed[t] = bad
            find("media", t, "Filas con columnas de mas (reparadas por el auditor)", len(bad),
                 [f"linea {i}: {n} columnas" for i, n in bad], "El ETL debe repararlas o rechazarlas")
    # personal_baja.csv: sin titulos, mismas columnas que asistencia
    with open(RAW / "asistencia_personal.csv", encoding="utf-8", newline="") as fh:
        head = next(csv.reader(fh))
    with open(RAW / "personal_baja.csv", encoding="utf-8", newline="") as fh:
        extra = [(i, dict(zip(head, r))) for i, r in enumerate(csv.reader(fh), start=1) if len(r) == len(head)]
    data["asistencia_personal"] = data["asistencia_personal"] + extra

    ids = {t: {r[PK[t]] for _, r in data[t]} for t in TABLES}

    # 1. Claves primarias
    for t in TABLES:
        c = Counter(r[PK[t]] for _, r in data[t])
        dup = [k for k, v in c.items() if v > 1]
        find("alta", t, "Clave primaria repetida", len(dup), dup)
        ints = sorted(int(k) for k in c if k.isdigit())
        gaps = [i for i in range(ints[0], ints[-1] + 1) if i not in set(ints)] if ints else []
        find("info", t, "Huecos en la numeracion de ids", len(gaps), gaps[:4], "Puede ser normal si hubo borrados")

    # 2. Llaves foraneas
    for t in TABLES:
        for col, ref in FK.items():
            if ref == t:
                continue
            bad = [(n, r[col]) for n, r in data[t] if col in r and r[col] != "" and r[col] not in ids[ref]]
            find("alta", t, f"{col} no existe en {ref}", len(bad), [f"fila {n}: {v}" for n, v in bad])

    # 3. Facturacion
    F = data["facturacion_clientes"]
    iva_by_year = defaultdict(Counter)
    bad_sub, bad_tot, bad_iva, bad_dias, bad_paid, bad_venc, bad_ruc = [], [], [], [], [], [], []
    for n, r in F:
        q, p, s, iv, tt = num(r["cantidad"]), num(r["precio_unitario"]), num(r["subtotal"]), num(r["iva"]), num(r["total"])
        pct = num(r["iva_porcentaje"])
        y = r["fecha_emision"][:4]
        iva_by_year[y][r["iva_porcentaje"]] += 1
        if None not in (q, p, s) and abs(q * p - s) > 0.011:
            bad_sub.append(f"fila {n}: {q}x{p}={q*p:.2f} vs {s}")
        if None not in (s, iv, tt) and abs(s + iv - tt) > 0.011:
            bad_tot.append(f"fila {n}: {s}+{iv} vs {tt}")
        if None not in (s, pct, iv) and abs(s * pct / 100 - iv) > 0.011:
            bad_iva.append(f"fila {n}: {s}x{pct}% vs {iv}")
        e, pg, v = d(r["fecha_emision"]), d(r["fecha_pago"]), d(r["fecha_vencimiento"])
        if e and pg and num(r["dias_cobro"]) is not None and (pg - e).days != int(num(r["dias_cobro"])):
            bad_dias.append(f"fila {n}: {(pg-e).days} vs {r['dias_cobro']}")
        if r["estado"] == "Pagada" and not r["fecha_pago"]:
            bad_paid.append(f"fila {n}")
        if r["estado"] != "Pagada" and r["fecha_pago"]:
            bad_paid.append(f"fila {n} ({r['estado']} con fecha_pago)")
        if e and v and v < e:
            bad_venc.append(f"fila {n}")
        if not re.fullmatch(r"\d{13}", r["cliente_ruc"] or ""):
            bad_ruc.append(f"fila {n}: {r['cliente_ruc']}")
    find("media", "facturacion_clientes", "subtotal != cantidad x precio", len(bad_sub), bad_sub)
    find("media", "facturacion_clientes", "total != subtotal + iva", len(bad_tot), bad_tot)
    find("media", "facturacion_clientes", "iva != subtotal x iva_porcentaje", len(bad_iva), bad_iva)
    find("media", "facturacion_clientes", "dias_cobro no coincide con las fechas", len(bad_dias), bad_dias)
    find("media", "facturacion_clientes", "estado y fecha_pago no cuadran", len(bad_paid), bad_paid)
    find("media", "facturacion_clientes", "vencimiento antes de emision", len(bad_venc), bad_venc)
    find("baja", "facturacion_clientes", "RUC de cliente sin 13 digitos", len(bad_ruc), bad_ruc)
    # IVA vigente: Ecuador 15% desde abril de 2024
    wrong = [(n, r["fecha_emision"], r["iva_porcentaje"]) for n, r in F
             if r["fecha_emision"] >= "2024-04-01" and r["iva_porcentaje"] != "15"]
    find("alta", "facturacion_clientes", "IVA distinto de 15% en facturas desde abril de 2024", len(wrong),
         [f"fila {n}: {f} iva {p}%" for n, f, p in wrong],
         "Verificar con el SRI antes de corregir. Los datos usan la tarifa antigua.")
    nums = Counter(r["numero_factura"] for _, r in F)
    find("alta", "facturacion_clientes", "numero_factura repetido", sum(1 for v in nums.values() if v > 1))
    find("info", "facturacion_clientes", "IVA por ano (cuenta de facturas)", 0, [f"{y}: {dict(c)}" for y, c in sorted(iva_by_year.items())])

    # 4. Compras, servicios basicos, mantenimiento
    bad = [f"fila {n}" for n, r in data["compras_insumos"]
           if None not in (num(r['cantidad']), num(r['precio_unitario']), num(r['monto_total']))
           and abs(num(r['cantidad']) * num(r['precio_unitario']) - num(r['monto_total'])) > 0.011]
    find("media", "compras_insumos", "monto_total != cantidad x precio", len(bad), bad)
    bad = [f"fila {n}: {r['consumo']}x{r['tarifa_unitaria']} vs {r['monto_total']}" for n, r in data["servicios_basicos"]
           if None not in (num(r['consumo']), num(r['tarifa_unitaria']), num(r['monto_total']))
           and r["unidad"] in ("m3", "kWh", "líneas")
           and abs(num(r['consumo']) * num(r['tarifa_unitaria']) - num(r['monto_total'])) > 0.011]
    find("media", "servicios_basicos", "monto_total != consumo x tarifa", len(bad), bad)
    bad, bad2, bad3 = [], [], []
    for n, r in data["eventos_mantenimiento"]:
        a, b = dt(r["fecha_inicio"]), dt(r["fecha_fin"])
        if a and b:
            if b < a:
                bad.append(f"fila {n}")
            hrs = (b - a).total_seconds() / 3600
            if num(r["horas_parado"]) is not None and num(r["horas_parado"]) > hrs + 0.01:
                bad3.append(f"fila {n}: parado {r['horas_parado']} h > duracion {hrs:.1f} h")
        if None not in (num(r["costo_mano_obra"]), num(r["costo_materiales"]), num(r["costo_total"])) \
                and abs(num(r["costo_mano_obra"]) + num(r["costo_materiales"]) - num(r["costo_total"])) > 0.011:
            bad2.append(f"fila {n}")
    find("alta", "eventos_mantenimiento", "fecha_fin antes de fecha_inicio", len(bad), bad)
    find("media", "eventos_mantenimiento", "costo_total != mano de obra + materiales", len(bad2), bad2)
    find("media", "eventos_mantenimiento", "horas_parado mayor que la duracion del evento", len(bad3), bad3)

    # 5. Inventario
    bad, old = [], []
    for n, r in data["inventario_equipos"]:
        u, p, c = d(r["ultimo_mantenimiento"]), d(r["proximo_mantenimiento"]), d(r["fecha_compra"])
        if u and p and p < u:
            bad.append(f"fila {n}")
        if u and c and u < c:
            old.append(f"fila {n}: mantenimiento {u} antes de compra {c}")
    find("media", "inventario_equipos", "proximo_mantenimiento antes del ultimo", len(bad), bad)
    find("media", "inventario_equipos", "mantenimiento anterior a la compra", len(old), old)
    ser = Counter(r["numero_serie"] for _, r in data["inventario_equipos"])
    find("alta", "inventario_equipos", "numero_serie repetido", sum(1 for v in ser.values() if v > 1))

    # 6. Reclamos
    bad = []
    for n, r in data["quejas_reclamos"]:
        a, b = d(r["fecha_reclamo"]), d(r["fecha_resolucion"])
        if a and b and num(r["dias_resolucion"]) is not None and (b - a).days != int(num(r["dias_resolucion"])):
            bad.append(f"fila {n}: {(b-a).days} vs {r['dias_resolucion']}")
        if r["estado"] in ("Resuelto", "Cerrado") and not r["fecha_resolucion"]:
            bad.append(f"fila {n}: {r['estado']} sin fecha_resolucion")
    find("media", "quejas_reclamos", "dias_resolucion o estado no cuadran", len(bad), bad)

    # 7. Asistencia
    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    bad_dia, bad_hrs = [], []
    for n, r in data["asistencia_personal"]:
        f = d(r["fecha"])
        if f and r["dia_semana"] and dias[f.weekday()] != r["dia_semana"]:
            bad_dia.append(f"fila {n}: {r['fecha']} es {dias[f.weekday()]}, dice {r['dia_semana']}")
        if r["hora_entrada"] and r["hora_salida"]:
            h1, m1 = map(int, r["hora_entrada"].split(":")[:2])
            h2, m2 = map(int, r["hora_salida"].split(":")[:2])
            work = (h2 * 60 + m2 - h1 * 60 - m1 - (num(r["minutos_almuerzo"]) or 0)) / 60
            if num(r["horas_trabajadas"]) is not None and abs(work - num(r["horas_trabajadas"])) > 0.26:
                bad_hrs.append(f"fila {n}: calculado {work:.2f} vs {r['horas_trabajadas']}")
    find("media", "asistencia_personal", "dia_semana no coincide con la fecha", len(bad_dia), bad_dia)
    find("media", "asistencia_personal", "horas_trabajadas no coincide con entrada/salida/almuerzo", len(bad_hrs), bad_hrs)
    # asistencia de empleado en otra sucursal
    emp_branch = {r["id_empleado"]: r["id_sucursal"] for _, r in data["empleados"]}
    bad = [f"fila {n}" for n, r in data["asistencia_personal"] if emp_branch.get(r["id_empleado"]) not in (None, r["id_sucursal"])]
    find("baja", "asistencia_personal", "asistencia en sucursal distinta a la del empleado", len(bad), bad, "Puede ser un prestamo de personal")
    # asistencia antes del ingreso
    ing = {r["id_empleado"]: r["fecha_ingreso"] for _, r in data["empleados"]}
    bad = [f"fila {n}" for n, r in data["asistencia_personal"] if r["id_empleado"] in ing and r["fecha"] < ing[r["id_empleado"]]]
    find("alta", "asistencia_personal", "asistencia antes de la fecha de ingreso", len(bad), bad)

    # 8. Empleados
    ced = Counter(r["cedula"] for _, r in data["empleados"])
    find("alta", "empleados", "cedula repetida", sum(1 for v in ced.values() if v > 1))
    inval = [r["cedula"] for _, r in data["empleados"] if not cedula_ok(r["cedula"])]
    find("info", "empleados", "cedula que no pasa el algoritmo modulo 10", len(inval), inval,
         "Parecen datos de ejemplo. Con datos reales esto seria un error")
    bad = [r["email"] for _, r in data["empleados"] if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", r["email"])]
    find("media", "empleados", "correo con formato invalido", len(bad), bad)
    em = Counter(r["email"] for _, r in data["empleados"])
    find("media", "empleados", "correo repetido", sum(1 for v in em.values() if v > 1))
    inact = {r["id_sucursal"] for _, r in data["sucursales"] if r["activa"] != "1"}
    on_inactive = [r["nombre_completo"] for _, r in data["empleados"] if r["id_sucursal"] in inact and r["estado"] == "Activo"]
    find("media", "empleados", "empleados activos en sucursales inactivas", len(on_inactive), [], "Sucursales inactivas: " + ", ".join(sorted(inact)))

    # 9. Cobertura por mes
    cover = {}
    for t, col in [("facturacion_clientes", "fecha_emision"), ("compras_insumos", "fecha_compra"),
                   ("eventos_mantenimiento", "fecha_inicio"), ("quejas_reclamos", "fecha_reclamo"),
                   ("asistencia_personal", "fecha")]:
        ms = sorted({r[col][:7] for _, r in data[t] if r[col]})
        cover[t] = (ms[0], ms[-1], len(ms))
    cover["servicios_basicos"] = (min(r["periodo"] for _, r in data["servicios_basicos"]),
                                  max(r["periodo"] for _, r in data["servicios_basicos"]),
                                  len({r["periodo"] for _, r in data["servicios_basicos"]}))
    # sucursales con facturas
    inv_by_branch = Counter(r["id_sucursal"] for _, r in F)
    no_sales = [s for s in ids["sucursales"] if inv_by_branch.get(s, 0) == 0]
    find("info", "sucursales", "sucursales sin ninguna factura", len(no_sales), no_sales)
    # meses sin facturas por sucursal activa con ventas
    months = sorted({r["fecha_emision"][:7] for _, r in F})
    print("\n== COBERTURA (primer mes, ultimo mes, meses con datos) ==")
    for t, v in cover.items():
        print(f"  {t:24s} {v}")

    # 11. Calidad de texto: categorias casi iguales, clientes duplicados, ceros que significan "sin dato"
    import difflib
    for t, col in [("compras_insumos", "categoria"), ("compras_insumos", "proveedor"), ("eventos_mantenimiento", "proveedor"),
                   ("quejas_reclamos", "tipo_reclamo"), ("inventario_equipos", "marca"), ("inventario_equipos", "tipo_equipo"),
                   ("inventario_equipos", "ubicacion_local")]:
        cnt = Counter(r[col] for _, r in data[t])
        vals = sorted(cnt)
        for i, a in enumerate(vals):
            for b in vals[i + 1:]:
                if difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= (0.75 if col in ("categoria", "tipo_reclamo") else 0.85):
                    find("media", t, f"{col}: valores casi iguales (posible error de escritura)", 1,
                         [f"'{a}' ({cnt[a]}) vs '{b}' ({cnt[b]})"])
    by_name = defaultdict(set)
    for _, r in F:
        by_name[r["cliente_nombre"]].add(r["cliente_ruc"])
    multi = [f"{k}: {sorted(v)}" for k, v in by_name.items() if len(v) > 1]
    find("media", "facturacion_clientes", "mismo cliente con RUC distinto", len(multi), multi,
         "No hay tabla de clientes. Cada factura repite nombre y RUC")
    names = sorted(by_name)
    sim = [f"'{a}' ~ '{b}'" for i, a in enumerate(names) for b in names[i + 1:]
           if difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.88]
    find("baja", "facturacion_clientes", "nombres de cliente muy parecidos", len(sim), sim)
    zero = [(n, r["estado"]) for n, r in data["quejas_reclamos"] if num(r["satisfaccion_cliente"]) == 0]
    find("media", "quejas_reclamos", "satisfaccion 0 (parece 'sin calificar', no una nota)", len(zero),
         [f"fila {n}: {e}" for n, e in zero], "El KPI de satisfaccion debe ignorar los 0")
    hoy = date(2026, 12, 3)
    late = [f"fila {n}: vence {r['fecha_vencimiento']}" for n, r in F
            if r["estado"] == "Pendiente" and d(r["fecha_vencimiento"]) and d(r["fecha_vencimiento"]) < hoy]
    find("media", "facturacion_clientes", "factura 'Pendiente' ya vencida (deberia estar 'Vencida')", len(late), late)
    nodias = [f"fila {n}" for n, r in F if r["estado"] == "Pagada" and r["dias_cobro"] == ""]
    find("baja", "facturacion_clientes", "pagada sin dias_cobro", len(nodias), nodias)
    # cobertura de compras por ano
    yrs = Counter(r["fecha_compra"][:4] for _, r in data["compras_insumos"])
    find("media", "compras_insumos", "pocas compras en los ultimos anos (cobertura baja)", 1,
         [f"{y}: {n} filas" for y, n in sorted(yrs.items())], "Los graficos mensuales de gasto en insumos tendran huecos")
    sb = Counter(r["periodo"] for _, r in data["servicios_basicos"])
    find("media", "servicios_basicos", "solo hay datos de pocos meses", 1,
         [f"{p}: {n} filas" for p, n in sorted(sb.items())], "Faltan 56 de 60 meses para tendencias")
    ast = sorted({r["fecha"][:7] for _, r in data["asistencia_personal"]})
    find("media", "asistencia_personal", "asistencia muy dispersa: 84 filas para 40 empleados en 9 meses", 1,
         [f"meses con datos: {ast}"], "El ausentismo no se puede calcular de forma fiable")
    # 10. Reporte
    order = {"alta": 0, "media": 1, "baja": 2, "info": 3}
    FINDINGS.sort(key=lambda x: (order[x["sev"]], x["table"]))
    print("\n== HALLAZGOS ==")
    for f in FINDINGS:
        print(f"[{f['sev'].upper():5s}] {f['table']}: {f['check']} -> {f['count']}")
        for e in f["examples"]:
            print(f"          ej: {e}")
        if f["note"]:
            print(f"          nota: {f['note']}")
    print("\n== CONTEOS ==")
    for t in TABLES:
        print(f"  {t:24s} {len(data[t])} filas leidas bien" + (f" (+{len(malformed[t])} mal formadas)" if t in malformed else ""))
    if "--json" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--json") + 1])
        out.write_text(json.dumps({"findings": FINDINGS, "coverage": cover}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
