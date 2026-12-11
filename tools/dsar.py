"""Derechos de las personas (LOPDP): buscar y anonimizar cédulas o RUC.

Uso:
  python tools/dsar.py buscar 1712345678
  python tools/dsar.py anonimizar 1712345678 --usuario admin
  python tools/dsar.py anonimizar 1790012345001 --usuario admin --si   (sin preguntar)

Lista en qué tablas aparece el dato (siempre oculto en pantalla) y, con
confirmación de un admin, lo anonimiza sin romper llaves: los ids no cambian,
así que las llaves foráneas siguen cerrando. La bitácora nunca se toca.
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.audit import registra  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import connect  # noqa: E402
from app.masking import mask_value  # noqa: E402


def digitos(valor: str) -> str:
    return re.sub(r"\D", "", valor or "")


def oculto(valor) -> str:
    return str(mask_value("dato", valor, "auditor"))


def _tablas(conn) -> set:
    return {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}


def buscar(conn, valor: str) -> list[dict]:
    """Devuelve [{tabla, columna, filas, muestra}] con el dato siempre oculto."""
    d = digitos(valor)
    texto = (valor or "").strip()
    hallazgos: list[dict] = []
    tablas = _tablas(conn)
    if "empleados" in tablas:
        col, par = None, []
        if d and 9 <= len(d) <= 10:
            # texto con ceros a la izquierda (la base guarda TEXT de 10)
            col, par = "cedula", [d.zfill(10)]
        elif "@" in texto:
            col, par = "email", [texto]
        elif texto.startswith("+") or (d and texto.replace(" ", "").replace("-", "") == d):
            col, par = "telefono", [texto]
        elif texto and not d:
            col, par = "nombre_completo", [f"%{texto}%"]
        if col:
            op = "LIKE" if (isinstance(par[0], str) and "%" in par[0]) else "="
            filas = conn.execute(f'SELECT * FROM empleados WHERE "{col}" {op} ?', par).fetchall()
            if filas:
                hallazgos.append({"tabla": "empleados", "columna": col, "filas": len(filas),
                                  "muestra": oculto(texto)})
    nombre = None
    if "empleados" in tablas and d and len(d) == 10:
        f = conn.execute("SELECT nombre_completo FROM empleados WHERE cedula=?", [d]).fetchone()
        nombre = f[0] if f else None
    if "facturacion_clientes" in tablas and d and len(d) == 13:
        n = conn.execute("SELECT COUNT(*) FROM facturacion_clientes WHERE cliente_ruc=?", [d]).fetchone()[0]
        if n:
            hallazgos.append({"tabla": "facturacion_clientes", "columna": "cliente_ruc",
                              "filas": n, "muestra": oculto(d)})
            f = conn.execute("SELECT cliente_nombre FROM facturacion_clientes WHERE cliente_ruc=? LIMIT 1", [d]).fetchone()
            nombre = (f[0] if f else None) or nombre
    if nombre and "quejas_reclamos" in tablas:
        n = conn.execute("SELECT COUNT(*) FROM quejas_reclamos WHERE cliente_nombre LIKE ?", [f"%{nombre}%"]).fetchone()[0]
        if n:
            hallazgos.append({"tabla": "quejas_reclamos", "columna": "cliente_nombre",
                              "filas": n, "muestra": oculto(nombre)})
    if nombre and "asistencia_personal" in tablas:
        n = conn.execute("SELECT COUNT(*) FROM asistencia_personal WHERE justificacion LIKE ? OR observaciones LIKE ? OR aprobado_por LIKE ?",
                         [f"%{nombre}%", f"%{nombre}%", f"%{nombre}%"]).fetchone()[0]
        if n:
            hallazgos.append({"tabla": "asistencia_personal", "columna": "texto libre",
                              "filas": n, "muestra": oculto(nombre)})
    if "quejas_reclamos" in tablas and "@" in texto:
        n = conn.execute("SELECT COUNT(*) FROM quejas_reclamos WHERE cliente_contacto=?", [texto]).fetchone()[0]
        if n:
            hallazgos.append({"tabla": "quejas_reclamos", "columna": "cliente_contacto",
                              "filas": n, "muestra": oculto(texto)})
    return hallazgos


def anonimizar(conn, valor: str, usuario: str, confirmar: bool = True) -> dict:
    """Anonimiza el dato. Solo admin, con confirmación. Devuelve {tabla: filas}."""
    fila = conn.execute("SELECT role FROM users WHERE username=?", [usuario]).fetchone()
    if not fila or fila[0] != "admin":
        raise PermissionError("solo un admin puede anonimizar")
    d = digitos(valor)
    resumen: dict[str, int] = {}
    tablas = _tablas(conn)
    if 9 <= len(d) <= 10 and "empleados" in tablas:
        ced = d.zfill(10)
        emp = conn.execute("SELECT id_empleado, nombre_completo, email, telefono FROM empleados WHERE cedula=?", [ced]).fetchone()
        if not emp:
            raise ValueError("dato no encontrado")
        eid, nombre, correo, tel = emp[0], emp[1], emp[2], emp[3]
        if confirmar:
            r = input(f"Anonimizar al empleado {oculto(nombre)} ({len(d)} dígitos)? (si/no): ")
            if r.strip().lower() != "si":
                return {}
        conn.execute("UPDATE empleados SET nombre_completo=?, cedula=?, email=?, telefono=?, salario_base=0 WHERE id_empleado=?",
                     [f"ANONIMIZADO {eid}", f"{9000000000 + int(eid):010d}", f"sin-correo-{eid}", "SIN-TELEFONO", eid])
        resumen["empleados"] = 1
        viejos = [x for x in (nombre, correo, tel, d) if x]
        n = 0
        for col in ("justificacion", "observaciones", "aprobado_por"):
            for v in viejos:
                n += conn.execute(f'UPDATE asistencia_personal SET "{col}"=REPLACE("{col}", ?, ?) WHERE "{col}" LIKE ?',
                                  [v, "[DATO OCULTO]", f"%{v}%"]).rowcount or 0
        resumen["asistencia_personal"] = n
    elif len(d) == 13 and "facturacion_clientes" in tablas:
        filas = conn.execute("SELECT DISTINCT cliente_ruc, cliente_nombre FROM facturacion_clientes WHERE cliente_ruc=?", [d]).fetchall()
        if not filas:
            raise ValueError("dato no encontrado")
        nombre = filas[0][1]
        if confirmar:
            r = input(f"Anonimizar al cliente {oculto(nombre)} ({len(d)} dígitos)? (si/no): ")
            if r.strip().lower() != "si":
                return {}
        nuevo_ruc = "9999000000000"
        cur = conn.execute("UPDATE facturacion_clientes SET cliente_ruc=?, cliente_nombre=? WHERE cliente_ruc=?",
                           [nuevo_ruc, "CLIENTE ANONIMIZADO", d])
        resumen["facturacion_clientes"] = cur.rowcount or 0
        conn.execute("UPDATE quejas_reclamos SET cliente_nombre=?, cliente_contacto=? WHERE cliente_nombre LIKE ?",
                     ["CLIENTE ANONIMIZADO", "SIN-CONTACTO", f"%{nombre}%"])
        resumen["quejas_reclamos"] = 1
        try:
            conn.execute("DELETE FROM powerbi_cliente_map WHERE ruc=?", [d])
        except Exception:
            pass
    else:
        raise ValueError("indica una cédula (10 dígitos) o un RUC (13 dígitos)")
    conn.commit()
    registra(conn, usuario, "dsar_anonimiza", ",".join(sorted(resumen)),
             f"dato={oculto(valor)} tablas={resumen}", "")
    return resumen


def main() -> None:
    ap = argparse.ArgumentParser(description="Buscar y anonimizar datos personales (LOPDP).")
    ap.add_argument("accion", choices=["buscar", "anonimizar"])
    ap.add_argument("valor")
    ap.add_argument("--db", default=str(settings.db_path))
    ap.add_argument("--usuario", default="admin")
    ap.add_argument("--si", action="store_true")
    ap.add_argument("--salida", default="", help="guarda el listado en un CSV (portabilidad)")
    args = ap.parse_args()
    conn = connect(Path(args.db))
    try:
        if args.accion == "buscar":
            halls = buscar(conn, args.valor)
            if not halls:
                print("sin resultados")
            for h in halls:
                print(f"{h['tabla']}.{h['columna']}: {h['filas']} filas (ej: {h['muestra']})")
            if args.salida:
                import csv
                with open(args.salida, "w", encoding="utf-8-sig", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(["tabla", "columna", "filas", "muestra_oculta"])
                    for h in halls:
                        w.writerow([h["tabla"], h["columna"], h["filas"], h["muestra"]])
                print("csv: " + args.salida)
        else:
            res = anonimizar(conn, args.valor, args.usuario, confirmar=not args.si)
            for t, n in res.items():
                print(f"{t}: {n} filas anonimizadas")
            print("queda en la bitácora; la bitácora no se borra")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
