"""Genera DATOS SINTETICOS de prueba para simular el uso del programa hasta fines de 2027.

IMPORTANTE: todo lo que sale de aqui es inventado. Vive en data/synthetic y nunca se mezcla con data/raw.
Es repetible: la misma semilla produce los mismos archivos.

Salida (data/synthetic):
  mensual/AAAA-MM/<tabla>.csv   un paquete por mes, de 2026-12 a 2027-12, para subir mes a mes (modo upsert)
  malos/*.csv|xlsx              archivos con un defecto cada uno + esperado.json (lo que el programa debe decir)
  esperado_kpis_mensual.csv     cifras calculadas aparte, para comparar con los KPIs del programa
  ESCENARIOS.md                 que pasa en cada mes y que se debe ver en pantalla

Uso:  python tools/make_test_data.py
"""
import calendar
import csv
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_data import RAW, load  # noqa: E402  (reusa el lector con reparaciones)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "synthetic"
RNG = random.Random(20270101)
FIRST = date(2026, 12, 3)  # el dia siguiente al ultimo dato real
MONTHS = [(2026, 12)] + [(2027, m) for m in range(1, 13)]
BRANCHES = [1, 2, 3, 4, 5]  # sucursales activas con ventas
FERIADOS = {date(2026, 12, 25), date(2027, 1, 1), date(2027, 2, 8), date(2027, 2, 9), date(2027, 3, 26),
            date(2027, 5, 24), date(2027, 8, 10), date(2027, 10, 9), date(2027, 11, 2), date(2027, 11, 3),
            date(2027, 12, 25)}  # aproximados: solo sirven para probar
MANAGER = "Carlos Eduardo Morales Vera"

SCENARIOS = {
    (2027, 3): "Cuatro emergencias criticas en la sucursal 2: el gasto de mantenimiento sube a $3.358 (un mes normal ronda $200 a $1.000) y las horas paradas a 55,6.",
    (2027, 6): "Sube 18% la tarifa de agua y luz en todas las sucursales. El total de servicios basicos sube cerca de 3,5% (de $5.552 a $5.748); se ve claro solo al mirar agua y luz.",
    (2027, 8): "Cobranza lenta: muchas facturas emitidas pasan de 35 dias para pagarse. La cartera vencida se ve en 2027-09 (sube de $299 a $2.875), porque una factura vence 30 dias despues de emitida.",
    (2027, 10): "Ola de 9 reclamos en la sucursal 3: la satisfaccion promedio baja a 3,0 (normal: 3,7 a 4,6) y las compensaciones suben a $984 (normal: $55 a $240).",
    (2027, 11): "Mes de ventas fuerte: el subtotal facturado sube a $5.166 (unos 50% sobre un mes normal). Sirve para probar picos en los graficos.",
}


def anon_maps(real_invoices):
    """Cambia nombres y RUC reales de clientes por nombres y RUC inventados (el RUC 99999... no existe)."""
    names = sorted({r["cliente_nombre"] for r in real_invoices})
    name_of = {n: f"Cliente de prueba {i:02d}" for i, n in enumerate(names, 1)}
    ruc_of_name = {name_of[n]: f"99999{i:05d}001" for i, n in enumerate(names, 1)}
    return name_of, ruc_of_name


def money(x):
    return f"{x:.2f}"


def rd(name):
    _, rows, _ = load(name)
    return [r for _, r in rows]


def month_end(y, m):
    return date(y, m, calendar.monthrange(y, m)[1])


def workdays(y, m, branch=None):
    out = []
    for d in range(1, calendar.monthrange(y, m)[1] + 1):
        dt_ = date(y, m, d)
        if dt_ >= FIRST and dt_.weekday() < 5:
            out.append(dt_)
    return out


def rand_day(y, m, last=28):
    days = [d for d in workdays(y, m) if d.day <= last and d not in FERIADOS]
    return RNG.choice(days)


def write_csv(path: Path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def header_of(name):
    with open(RAW / f"{name}.csv", encoding="utf-8", newline="") as fh:
        return next(csv.reader(fh))


def main():
    real = {n: rd(n) for n in ["empleados", "sucursal_servicio", "servicios", "facturacion_clientes", "compras_insumos",
                               "servicios_basicos", "eventos_mantenimiento", "quejas_reclamos", "asistencia_personal"]}
    # asistencia real incluye personal_baja
    with open(RAW / "personal_baja.csv", encoding="utf-8", newline="") as fh:
        h = header_of("asistencia_personal")
        real["asistencia_personal"] += [dict(zip(h, r)) for r in csv.reader(fh) if len(r) == len(h)]

    maxid = {
        "facturacion_clientes": max(int(r["id_factura"]) for r in real["facturacion_clientes"]),
        "compras_insumos": max(int(r["id_compra"]) for r in real["compras_insumos"]),
        "servicios_basicos": max(int(r["id_registro"]) for r in real["servicios_basicos"]),
        "eventos_mantenimiento": max(int(r["id_evento"]) for r in real["eventos_mantenimiento"]),
        "quejas_reclamos": max(int(r["id_reclamo"]) for r in real["quejas_reclamos"]),
        "asistencia_personal": max(int(r["id_asistencia"]) for r in real["asistencia_personal"]),
    }
    next_id = dict(maxid)

    def nid(t):
        next_id[t] += 1
        return next_id[t]

    # ---- catalogos tomados de los datos reales ----
    price = {(int(r["id_sucursal"]), int(r["id_servicio"])): float(r["precio_final"])
             for r in real["sucursal_servicio"] if r["activo"] == "1" and r["disponibilidad"] == "Disponible"
             and int(r["id_sucursal"]) in BRANCHES}
    svc_active = {int(r["id_servicio"]) for r in real["servicios"] if r["activo"] == "1"}
    branch_services = {b: [s for (bb, s) in price if bb == b and s in svc_active] for b in BRANCHES}
    _, ruc_of = anon_maps(real["facturacion_clientes"])  # clientes inventados: nada de nombres ni RUC reales
    clients = sorted(ruc_of)
    vend = {}
    for b in BRANCHES:
        c = Counter(r["vendedor_id"] for r in real["facturacion_clientes"] if int(r["id_sucursal"]) == b)
        vend[b] = c.most_common(1)[0][0]
    inv_seq = {b: max(int(r["numero_factura"].split("-")[2]) for r in real["facturacion_clientes"]
                      if int(r["id_sucursal"]) == b) for b in BRANCHES}
    metodo_w = ["Transferencia"] * 65 + ["Efectivo"] * 33 + ["Tarjeta"] * 2

    # =========================== FACTURACION (linea de tiempo completa) ===========================
    invoices = []
    for (y, m) in MONTHS:
        boost = 1.4 if (y, m) == (2027, 11) else 1.0
        for b in BRANCHES:
            n = max(1, round(RNG.randint(2, 4) * boost))
            for _ in range(n):
                emi = rand_day(y, m)
                svc = RNG.choice(branch_services[b])
                qty = RNG.choice([1, 2, 3, 4, 5, 8, 10])
                pu = price[(b, svc)]
                sub = round(qty * pu, 2)
                iva = round(sub * 0.15, 2)
                slow = (y, m) == (2027, 8) and RNG.random() < 0.55
                dias = RNG.randint(36, 75) if slow else RNG.choices([13, 14, 15, 16, 20], [20, 35, 25, 12, 8])[0]
                if RNG.random() < 0.02:
                    dias = None  # nunca paga en el periodo simulado
                inv_seq[b] += 1
                cn = RNG.choice(clients)
                invoices.append({
                    "id": nid("facturacion_clientes"), "b": b, "svc": svc, "num": f"001-{b:03d}-{inv_seq[b]:09d}",
                    "emi": emi, "ven": emi + timedelta(days=30), "cn": cn, "ruc": ruc_of[cn], "qty": qty, "pu": pu,
                    "sub": sub, "iva": iva, "tot": round(sub + iva, 2), "dias": dias,
                    "pay": emi + timedelta(days=dias) if dias else None, "met": RNG.choice(metodo_w), "vend": vend[b]})

    def inv_row(i, asof):
        paid = i["pay"] and i["pay"] <= asof
        estado = "Pagada" if paid else ("Vencida" if asof > i["ven"] else "Pendiente")
        return [i["id"], i["b"], i["svc"], i["num"], i["emi"], i["ven"], i["cn"], i["ruc"], i["qty"], money(i["pu"]),
                money(i["sub"]), 15, money(i["iva"]), money(i["tot"]), estado, i["pay"] if paid else "",
                i["dias"] if paid else "", i["met"], i["vend"], i["emi"]]

    # =========================== SERVICIOS BASICOS ===========================
    last = {}
    for r in real["servicios_basicos"]:
        last[(int(r["id_sucursal"]), r["tipo_servicio"])] = r
    types = sorted({k[1] for k in last})
    base = {}
    for b in BRANCHES:
        for t in types:
            ref = last.get((b, t)) or last.get((1, t))
            base[(b, t)] = (ref["unidad"], float(ref["tarifa_unitaria"]), float(ref["consumo"]))
    utilities = {}  # (y,m,b,t) -> fila
    for (y, m) in MONTHS:
        for b in BRANCHES:
            for t in types:
                unit, tar, con = base[(b, t)]
                if t in ("Agua", "Luz"):
                    tar = tar * (1.18 if (y, m) >= (2027, 6) else 1.0)
                    con = con * RNG.uniform(0.92, 1.1)
                tar = round(tar, 2)
                con = round(con) if unit != "Mbps" else con
                monto = round(con * tar, 2) if unit in ("m3", "kWh", "líneas") else round(tar, 2)
                utilities[(y, m, b, t)] = {"id": None, "unit": unit, "tar": round(tar, 2), "con": int(con), "monto": monto}
    # los ids reales del periodo 2026-11 se actualizan (Pendiente -> Pagado) en el paquete de 2026-12
    real_nov = [r for r in real["servicios_basicos"] if r["periodo"] == "2026-11"]
    for (y, m) in MONTHS:
        for b in BRANCHES:
            for t in types:
                utilities[(y, m, b, t)]["id"] = nid("servicios_basicos")

    # =========================== COMPRAS ===========================
    fix_cat = {"Limpiedad": "Limpieza"}
    fix_prov = {"Limpiedad Total": "Limpieza Total"}
    catalog = Counter()
    for r in real["compras_insumos"]:
        catalog[(fix_prov.get(r["proveedor"], r["proveedor"]), fix_cat.get(r["categoria"], r["categoria"]),
                 r["descripcion"], float(r["precio_unitario"]))] += 1
    items = sorted(catalog)
    purchases = []
    for (y, m) in MONTHS:
        for b in BRANCHES:
            for _ in range(RNG.randint(1, 3)):
                prov, cat, desc, pu = RNG.choice(items)
                pu = round(pu * RNG.uniform(0.97, 1.06), 2)
                qty = RNG.choice([1, 2, 5, 10, 20, 50])
                d = rand_day(y, m)
                purchases.append([nid("compras_insumos"), b, d, prov, cat, desc, qty, money(pu), money(qty * pu),
                                  RNG.choice(["Transferencia", "Efectivo", "Tarjeta"]),
                                  f"FAC-{prov[:2].upper()}-{RNG.randint(1000, 9999)}", "Pagado", d])

    # =========================== MANTENIMIENTO ===========================
    ev_types = Counter((r["tipo_evento"], r["categoria"], r["descripcion"], r["proveedor"]) for r in real["eventos_mantenimiento"])
    ev_items = sorted(ev_types)
    events = []
    EV = []
    for (y, m) in MONTHS:
        for _ in range(RNG.randint(2, 4)):
            events.append(("normal", y, m, RNG.choice(BRANCHES)))
        if (y, m) == (2027, 3):
            events += [("crisis", y, m, 2)] * 4
    for kind, y, m, b in events:
        tipo, cat, desc, prov = RNG.choice(ev_items)
        d = rand_day(y, m, last=24)
        start = datetime(d.year, d.month, d.day, RNG.choice([8, 9, 10, 14, 15]), RNG.choice([0, 30]))
        hrs = round(RNG.uniform(6, 14), 1) if kind == "crisis" else round(RNG.choice([0.5, 1, 1.5, 2, 3, 4.5, 6]), 1)
        mo = round(RNG.uniform(250, 520), 2) if kind == "crisis" else round(RNG.uniform(40, 260), 2)
        ma = round(RNG.uniform(200, 600), 2) if kind == "crisis" else round(RNG.choice([0, 20, 45, 80, 120]), 2)
        grav = "Crítica" if kind == "crisis" else RNG.choices(["Baja", "Media", "Alta"], [50, 35, 15])[0]
        cat2 = "Emergencia" if kind == "crisis" else cat
        end = start + timedelta(hours=hrs)
        events_row = [nid("eventos_mantenimiento"), b, tipo, cat2, desc, start.strftime("%Y-%m-%d %H:%M"),
                      end.strftime("%Y-%m-%d %H:%M"), hrs, money(mo), money(ma), money(mo + ma), prov,
                      RNG.choice([0, 0, 0, 1]), grav, "Resuelto", "", d]
        EV.append((y, m, events_row))

    # =========================== RECLAMOS ===========================
    types_q = Counter((r["tipo_reclamo"], r["descripcion"], r["solucion_aplicada"]) for r in real["quejas_reclamos"])
    q_items = sorted(types_q)
    emp_by_branch = defaultdict(list)
    for e in real["empleados"]:
        emp_by_branch[int(e["id_sucursal"])].append(e)
    complaints = []
    for (y, m) in MONTHS:
        for b in BRANCHES:
            n = RNG.choice([0, 1, 1, 2])
            if (y, m) == (2027, 10) and b == 3:
                n = 9
            for _ in range(n):
                complaints.append({"id": nid("quejas_reclamos"), "y": y, "m": m, "b": b,
                                   "surge": (y, m) == (2027, 10) and b == 3, "d": rand_day(y, m, last=22)})
    chan = ["WhatsApp"] * 4 + ["Email"] * 4 + ["Teléfono"] * 3
    for c in complaints:
        tipo, desc, sol = RNG.choice(q_items)
        c.update({"tipo": tipo, "desc": desc, "sol": sol, "canal": RNG.choice(chan),
                  "svc": RNG.choice(branch_services[c["b"]]), "cli": RNG.choice(clients),
                  "grav": RNG.choices(["Baja", "Media", "Alta"], [20, 55, 25])[0],
                  "dias": RNG.randint(1, 5), "emp": RNG.choice(emp_by_branch[c["b"]])["id_empleado"]})
        c["res"] = c["d"] + timedelta(days=c["dias"])
        if c["surge"]:
            c["sat"] = RNG.choice([1, 2, 2, 3])
            c["comp"] = round(RNG.uniform(40, 120), 2)
            c["dias"] = RNG.randint(8, 14)
            c["res"] = c["d"] + timedelta(days=c["dias"])
        else:
            c["sat"] = RNG.choice([3, 4, 4, 5, 5])
            c["comp"] = RNG.choice([0, 0, 25, 40, 55])

    def q_row(c, asof):
        done = c["res"] <= asof
        phone = f"+5939{RNG.randint(80000000, 99999999)}"
        base_ = [c["id"], c["b"], c["svc"], "", c["d"], c["cli"], phone, c["canal"], c["tipo"], c["desc"], c["grav"]]
        if done:
            return base_ + ["Resuelto", c["res"], c["dias"], c["sol"], c["sat"], money(c["comp"]), c["emp"], c["d"]]
        return base_ + ["En proceso", "", "", "", "0.00", "0.00", c["emp"], c["d"]]

    # =========================== ASISTENCIA ===========================
    att = defaultdict(list)  # (y,m) -> filas
    emps = [e for e in real["empleados"] if e["estado"] == "Activo"]
    in_hour = {1: (8, 0), 2: (8, 0), 3: (9, 0), 4: (7, 0), 5: (8, 0)}
    vac = {}  # (empleado) -> dias restantes de vacaciones
    for (y, m) in MONTHS:
        for e in emps:
            b = int(e["id_sucursal"])
            half = e["tipo_contrato"] == "Medio tiempo"
            hh, mm = in_hour[b]
            vac_days = set()
            if RNG.random() < 0.12:  # un bloque de vacaciones corto en el mes
                wd = [d for d in workdays(y, m) if d not in FERIADOS]
                if len(wd) > 6:
                    s = RNG.randint(0, len(wd) - 4)
                    vac_days = set(wd[s:s + RNG.choice([2, 3, 5])])
            for d in workdays(y, m):
                dow = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"][d.weekday()]
                rid = nid("asistencia_personal")
                pre = [rid, e["id_empleado"], b, d, dow]
                if d in FERIADOS:
                    att[(y, m)].append(pre + ["Normal", "No Laborable", "", "", "", "", 0, "0.00", "0.00", "0.00", "0.00", 0, 1,
                                              "", "", "Feriado nacional", d])
                    continue
                if d in vac_days:
                    att[(y, m)].append(pre + ["Vacaciones", "Justificado", "", "", "", "", 0, "0.00", "0.00", "0.00", "0.00", 0, 0,
                                              "Vacaciones anuales aprobadas", MANAGER, "Vacaciones", d])
                    continue
                r = RNG.random()
                if r < 0.012:
                    att[(y, m)].append(pre + ["Normal", "Falta", "", "", "", "", 0, "8.00", "0.00", "0.00", "8.00", 0, 0,
                                              "", "", "Falta injustificada", d])
                    continue
                prog = 4.0 if half else 8.0
                lunch = 0 if half else 60
                late = RNG.choice([5, 10, 15, 30]) if r < 0.06 else 0
                t_in = datetime(d.year, d.month, d.day, hh, mm) + timedelta(minutes=late)
                recover = late and RNG.random() < 0.5
                span = prog + (lunch / 60)
                extra = RNG.choice([1.0, 2.0]) if (not half and RNG.random() < 0.05) else 0.0
                t_out = datetime(d.year, d.month, d.day, hh, mm) + timedelta(hours=span + extra) + \
                    (timedelta(minutes=late) if recover else timedelta())
                worked = prog + extra - (0 if recover else late / 60)
                absent = 0.0 if recover else round(late / 60, 2)
                state = "Tardanza" if late else "Presente"
                obs = ("Recuperó " + str(late) + " min al final" if recover else f"No recuperó {late} min") if late else \
                    ("Horas extra por cierre contable" if extra else "Jornada completa")
                lun_a = "" if half else "13:00"
                lun_b = "" if half else "14:00"
                att[(y, m)].append(pre + ["Normal", state, t_in.strftime("%H:%M"), t_out.strftime("%H:%M"), lun_a, lun_b, lunch,
                                          money(prog), money(worked), money(extra), money(absent), late, 0, "", "", obs, d])

    # =========================== ESCRITURA DE PAQUETES MENSUALES ===========================
    h = {n: header_of(n) for n in ["facturacion_clientes", "compras_insumos", "servicios_basicos",
                                   "eventos_mantenimiento", "quejas_reclamos", "asistencia_personal"]}
    expected = []
    nov_rows = {(int(r["id_sucursal"]), r["tipo_servicio"]): r for r in real_nov}
    for idx, (y, m) in enumerate(MONTHS):
        asof = month_end(y, m)
        start = date(y, m, 1)
        prev = MONTHS[idx - 1] if idx else None
        folder = OUT / "mensual" / f"{y}-{m:02d}"
        # facturas: nuevas del mes + antiguas que cambiaron de estado en el mes
        rows = []
        for i in invoices:
            new = (i["emi"].year, i["emi"].month) == (y, m)
            changed = i["emi"] < start and (
                (i["pay"] and start <= i["pay"] <= asof) or (not (i["pay"] and i["pay"] < start) and start <= i["ven"] <= asof))
            if new or changed:
                rows.append(inv_row(i, asof))
        write_csv(folder / "facturacion_clientes.csv", h["facturacion_clientes"], rows)
        write_csv(folder / "compras_insumos.csv", h["compras_insumos"], [p for p in purchases if (p[2].year, p[2].month) == (y, m)])
        # servicios basicos: periodo del mes (Pendiente) + periodo anterior pagado
        ub = []
        for b in BRANCHES:
            for t in types:
                u = utilities[(y, m, b, t)]
                ub.append([u["id"], b, t, f"{y}-{m:02d}", y, m, u["con"], u["unit"], money(u["tar"]), money(u["monto"]),
                           "Pendiente", "", "Factura por vencer", month_end(y, m)])
        if prev:
            for b in BRANCHES:
                for t in types:
                    u = utilities[(prev[0], prev[1], b, t)]
                    pay = date(y, m, RNG.randint(5, 12))
                    ub.append([u["id"], b, t, f"{prev[0]}-{prev[1]:02d}", prev[0], prev[1], u["con"], u["unit"], money(u["tar"]),
                               money(u["monto"]), "Pagado", pay, "", date(prev[0], prev[1], 1)])
        else:  # 2026-12: actualiza los 12 registros reales de 2026-11 (de Pendiente a Pagado)
            for (b, t), r in sorted(nov_rows.items()):
                ub.append([r["id_registro"], r["id_sucursal"], r["tipo_servicio"], r["periodo"], r["año"], r["mes"], r["consumo"],
                           r["unidad"], r["tarifa_unitaria"], r["monto_total"], "Pagado", date(2026, 12, RNG.randint(5, 12)),
                           "", r["creado_en"]])
        write_csv(folder / "servicios_basicos.csv", h["servicios_basicos"], ub)
        write_csv(folder / "eventos_mantenimiento.csv", h["eventos_mantenimiento"], [r for (yy, mm_, r) in EV if (yy, mm_) == (y, m)])
        # reclamos: nuevos del mes (estado al cierre) + antiguos resueltos en el mes
        qr = []
        for c in complaints:
            new = (c["y"], c["m"]) == (y, m)
            changed = (c["y"], c["m"]) < (y, m) and start <= c["res"] <= asof
            if new or changed:
                qr.append(q_row(c, asof))
        write_csv(folder / "quejas_reclamos.csv", h["quejas_reclamos"], qr)
        write_csv(folder / "asistencia_personal.csv", h["asistencia_personal"], att[(y, m)])

        # ---- cifras esperadas del mes (solo filas sinteticas, estado final) ----
        inv_m = [i for i in invoices if (i["emi"].year, i["emi"].month) == (y, m)]
        a = att[(y, m)]
        expected.append({
            "mes": f"{y}-{m:02d}",
            "facturas_emitidas": len(inv_m),
            "ingresos_subtotal": round(sum(i["sub"] for i in inv_m), 2),
            "iva": round(sum(i["iva"] for i in inv_m), 2),
            "servicios_prestados": sum(i["qty"] for i in inv_m),
            "compras_monto": round(sum(float(p[8]) for p in purchases if (p[2].year, p[2].month) == (y, m)), 2),
            "servicios_basicos_monto": round(sum(u["monto"] for (yy, mm_, bb, tt), u in utilities.items() if (yy, mm_) == (y, m)), 2),
            "mantenimiento_costo": round(sum(float(r[10]) for (yy, mm_, r) in EV if (yy, mm_) == (y, m)), 2),
            "horas_parado": round(sum(float(r[7]) for (yy, mm_, r) in EV if (yy, mm_) == (y, m)), 1),
            "eventos_mantenimiento": sum(1 for (yy, mm_, r) in EV if (yy, mm_) == (y, m)),
            "reclamos_recibidos": sum(1 for c in complaints if (c["y"], c["m"]) == (y, m)),
            "compensaciones": round(sum(c["comp"] for c in complaints if (c["y"], c["m"]) == (y, m)), 2),
            "satisfaccion_promedio": round(sum(c["sat"] for c in complaints if (c["y"], c["m"]) == (y, m)) /
                                           max(1, sum(1 for c in complaints if (c["y"], c["m"]) == (y, m))), 2),
            "horas_trabajadas": round(sum(float(r[13]) for r in a), 2),
            "horas_extra": round(sum(float(r[14]) for r in a), 2),
            "horas_programadas": round(sum(float(r[12]) for r in a), 2),
            "horas_ausencia": round(sum(float(r[15]) for r in a), 2),
            "filas_asistencia": len(a),
            "escenario": SCENARIOS.get((y, m), ""),
        })
    keys = list(expected[0])
    write_csv(OUT / "esperado_kpis_mensual.csv", keys, [[e[k] for k in keys] for e in expected])
    write_bad_files(real, h)
    write_readme(expected)
    count = Counter()
    for p in (OUT / "mensual").glob("*/*.csv"):
        count[p.stem] += sum(1 for _ in open(p, encoding="utf-8")) - 1
    print("OK. Filas sinteticas por tabla (suma de los 13 paquetes, incluye actualizaciones):")
    for k, v in sorted(count.items()):
        print(f"  {k:24s} {v}")
    print(f"Carpeta: {OUT}")


# ------------------------------------------------------------------------------------------
def write_bad_files(real, h):
    """Archivos con UN defecto cada uno. esperado.json dice que debe responder el programa."""
    bad = OUT / "malos"
    head = h["facturacion_clientes"]
    name_of, ruc_of_name = anon_maps(real["facturacion_clientes"])
    base = [list(r.values()) for r in real["facturacion_clientes"][:6]]
    for r in base:  # se cambia el cliente real por uno inventado
        r[head.index("cliente_nombre")] = name_of[r[head.index("cliente_nombre")]]
        r[head.index("cliente_ruc")] = ruc_of_name[r[head.index("cliente_nombre")]]

    def mk(name, rows, header=None, delim=","):
        p = bad / name
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, delimiter=delim)
            w.writerow(header or head)
            w.writerows(rows)

    def edit(rows, i, col, val):
        rows = [list(r) for r in rows]
        rows[i][head.index(col)] = val
        return rows

    exp = []
    mk("00_bueno.csv", base)
    exp.append({"file": "00_bueno.csv", "table": "facturacion_clientes", "can_commit": True, "errors": [], "warnings": []})
    mk("01_fecha_mala.csv", edit(base, 2, "fecha_emision", "31/02/2026"))
    exp.append({"file": "01_fecha_mala.csv", "can_commit": False, "errors": [{"row": 4, "column": "fecha_emision", "code": "BAD_TYPE"}]})
    mk("02_falta_obligatorio.csv", edit(base, 1, "cliente_nombre", ""))
    exp.append({"file": "02_falta_obligatorio.csv", "can_commit": False, "errors": [{"row": 3, "column": "cliente_nombre", "code": "MISSING_REQUIRED"}]})
    mk("03_sucursal_inexistente.csv", edit(base, 0, "id_sucursal", "99"))
    exp.append({"file": "03_sucursal_inexistente.csv", "can_commit": False, "errors": [{"row": 2, "column": "id_sucursal", "code": "FK_NOT_FOUND"}]})
    dup = [list(r) for r in base]
    dup[3][0] = dup[1][0]
    mk("04_id_repetido.csv", dup)
    exp.append({"file": "04_id_repetido.csv", "can_commit": False, "errors": [{"row": 5, "column": "id_factura", "code": "DUPLICATE_PK"}]})
    mk("05_numero_en_letras.csv", edit(base, 4, "cantidad", "diez"))
    exp.append({"file": "05_numero_en_letras.csv", "can_commit": False, "errors": [{"row": 6, "column": "cantidad", "code": "BAD_TYPE"}]})
    mk("06_cantidad_negativa.csv", edit(base, 0, "cantidad", "-3"))
    exp.append({"file": "06_cantidad_negativa.csv", "can_commit": False, "errors": [{"row": 2, "column": "cantidad", "code": "OUT_OF_RANGE"}]})
    mk("07_formula_en_texto.csv", edit(base, 1, "cliente_nombre", "=HYPERLINK(\"http://x\",\"clic\")"))
    exp.append({"file": "07_formula_en_texto.csv", "can_commit": True, "errors": [], "warnings": [{"row": 3, "column": "cliente_nombre", "code": "FORMULA_LIKE"}]})
    mk("08_total_no_cuadra.csv", edit(base, 3, "total", "999.99"))
    exp.append({"file": "08_total_no_cuadra.csv", "can_commit": True, "errors": [], "warnings": [{"row": 5, "code": "RULE_MISMATCH"}]})
    mk("09_iva_viejo_2026.csv", edit(edit(edit(edit(base, 0, "fecha_emision", "2026-06-10"), 0, "iva_porcentaje", "12"), 0, "iva", money(float(base[0][head.index('subtotal')]) * 0.12)), 0, "total", money(float(base[0][head.index('subtotal')]) * 1.12)))
    exp.append({"file": "09_iva_viejo_2026.csv", "can_commit": True, "errors": [], "warnings": [{"row": 2, "code": "IVA_TARIFA"}],
                "note": "Regla nueva sugerida: desde 2024-04-01 el IVA general es 15%. Verificar con el SRI."})
    mk("10_falta_columna.csv", [[v for i, v in enumerate(r) if head[i] != "cliente_ruc"] for r in base],
       header=[c for c in head if c != "cliente_ruc"])
    exp.append({"file": "10_falta_columna.csv", "can_commit": False, "errors": [{"code": "MISSING_COLUMN", "column": "cliente_ruc"}]})
    order = list(reversed(range(len(head))))
    mk("11_columnas_en_otro_orden.csv", [[r[i] for i in order] for r in base], header=[head[i] for i in order])
    exp.append({"file": "11_columnas_en_otro_orden.csv", "can_commit": True, "errors": [], "warnings": []})
    mk("12_punto_y_coma.csv", base, delim=";")
    exp.append({"file": "12_punto_y_coma.csv", "can_commit": True, "errors": [], "warnings": []})
    mk("13_tildes_rotas.csv", edit(base, 0, "cliente_nombre", "Cafeter\u00c3\u00ada de prueba"))
    exp.append({"file": "13_tildes_rotas.csv", "can_commit": True, "errors": [], "warnings": [],
                "note": "El programa debe guardar 'Cafetería de prueba' (arregla el texto)"})
    p = bad / "14_no_es_excel.xlsx"
    p.write_text("esto no es un Excel, es texto con extension .xlsx", encoding="utf-8")
    exp.append({"file": "14_no_es_excel.xlsx", "can_commit": False, "errors": [{"code": "NOT_A_SPREADSHEET"}]})
    mk("15_sin_titulos.csv", base, header=base[0])
    # (la primera fila de datos hace de titulos: no coincide con ningun contrato)
    exp.append({"file": "15_sin_titulos.csv", "can_commit": False, "errors": [{"code": "UNKNOWN_TABLE"}]})
    wrong = [list(r) for r in base]
    wrong[2][head.index("subtotal")] = "abc"
    mk("16_varios_errores.csv", edit(edit(wrong, 0, "id_sucursal", "99"), 4, "cantidad", ""))
    exp.append({"file": "16_varios_errores.csv", "can_commit": False,
                "errors": [{"row": 2, "column": "id_sucursal", "code": "FK_NOT_FOUND"},
                           {"row": 4, "column": "subtotal", "code": "BAD_TYPE"},
                           {"row": 6, "column": "cantidad", "code": "MISSING_REQUIRED"}]})
    # Excel real (fechas y numeros como celdas de verdad)
    try:
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Datos"
        ws.append(head)
        for r in base:
            row = []
            for c, v in zip(head, r):
                if c in ("fecha_emision", "fecha_vencimiento", "fecha_pago", "creado_en") and v:
                    row.append(datetime.strptime(v, "%Y-%m-%d"))
                elif c in ("cantidad", "id_factura", "id_sucursal", "id_servicio", "vendedor_id", "dias_cobro", "iva_porcentaje") and v:
                    row.append(int(v))
                elif c in ("precio_unitario", "subtotal", "iva", "total") and v:
                    row.append(float(v))
                else:
                    row.append(v)
            ws.append(row)
        wb.save(bad / "17_excel_bueno.xlsx")
        exp.append({"file": "17_excel_bueno.xlsx", "can_commit": True, "errors": [], "warnings": [],
                    "note": "Fechas y numeros son celdas reales de Excel"})
        wb2 = openpyxl.Workbook()
        ws2 = wb2.active
        ws2.append(head)
        for i, r in enumerate(base):
            ws2.append(["ayer" if (c == "fecha_emision" and i == 1) else v for c, v in zip(head, r)])
        wb2.save(bad / "18_excel_fecha_texto.xlsx")
        exp.append({"file": "18_excel_fecha_texto.xlsx", "can_commit": False,
                    "errors": [{"row": 3, "column": "fecha_emision", "code": "BAD_TYPE"}]})
    except ImportError:
        pass
    for e in exp:
        e.setdefault("table", "facturacion_clientes")
    (bad / "esperado.json").write_text(json.dumps(exp, ensure_ascii=False, indent=1), encoding="utf-8")
    (bad / "LEEME.txt").write_text(
        "Archivos de prueba con un defecto cada uno. DATOS SINTETICOS.\n"
        "esperado.json dice que debe responder el programa en cada caso.\n"
        "Falta aqui un archivo de mas de 10 MB: la prueba automatica lo crea al vuelo.\n", encoding="utf-8")


def write_readme(expected):
    lines = ["# Datos sintéticos de prueba (inventados)", "",
             "**Esta carpeta es de prueba.** Nombres de clientes, RUC, telefonos y reclamos son inventados. No mezclar con `data/raw`. No usar en informes reales.", "",
             "Excepciones: precios, servicios, ids de empleados y sucursales vienen de los datos reales, y 12 filas de servicios basicos de 2026-11 se copian tal cual (montos de luz, agua y otros; no tienen datos personales). Los archivos de `malos/` parten de 6 facturas reales con el cliente cambiado.", "",
             "Generado por `tools/make_test_data.py` (semilla fija: sale igual cada vez).", "",
             "## Qué hay", "",
             "- `mensual/AAAA-MM/`: un paquete por mes, de 2026-12 a 2027-12. Subir **en orden** y con modo **upsert**: "
             "cada paquete trae filas nuevas y filas viejas que cambiaron de estado (factura pagada, reclamo resuelto, servicio básico pagado).",
             "- `malos/`: archivos con un defecto cada uno y `esperado.json` con la respuesta correcta.",
             "- `esperado_kpis_mensual.csv`: cifras calculadas aparte, solo con filas sintéticas, para comparar con los KPIs del programa.", "",
             "## Qué pasa cada mes", "", "| Mes | Qué se debe ver |", "|---|---|"]
    for (y, m), txt in sorted(SCENARIOS.items()):
        lines.append(f"| {y}-{m:02d} | {txt} |")
    lines += ["| 2026-12 | Actualiza los 12 registros reales de servicios básicos de 2026-11 (de Pendiente a Pagado). El mes real termina el 2026-12-02. |",
              "", "## Límites", "",
              "- 2026-12 solo trae datos desde el 2026-12-03.", "- Los feriados son aproximados.",
              "- Las cédulas, RUC y teléfonos de los clientes salen de los datos reales o son inventados; no son personas reales.",
              "- No hay datos de empleados nuevos, ni equipos nuevos: esas tablas no cambian.", ""]
    (OUT / "ESCENARIOS.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
