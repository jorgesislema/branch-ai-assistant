"""Esquema para la IA: todas las columnas con tipo y valores permitidos, sin restringidas.

Se arma desde app/contracts.json. Las columnas con classification restricted
se quitan para el rol (la IA ni las conoce). Agrega llaves entre tablas y
6 ejemplos de pregunta con su SQL correcto.
"""
from __future__ import annotations

from app.ai_gateway import MAX_INPUT_CHARS

EJEMPLOS = [
    ("¿Cuántas facturas hay en la sucursal 1?",
     "SELECT COUNT(*) AS total FROM facturacion_clientes WHERE id_sucursal = 1"),
    ("¿Cuántas facturas están vencidas?",
     "SELECT COUNT(*) AS vencidas FROM facturacion_clientes WHERE estado = 'Vencida'"),
    ("Total facturado en 2025",
     "SELECT ROUND(SUM(total), 2) AS total FROM facturacion_clientes WHERE fecha_emision BETWEEN '2025-01-01' AND '2025-12-31'"),
    ("¿Cuántos empleados activos hay?",
     "SELECT COUNT(*) AS activos FROM empleados WHERE estado = 'Activo'"),
    ("Reclamos por estado",
     "SELECT estado, COUNT(*) AS n FROM quejas_reclamos GROUP BY estado"),
    ("Gasto de luz por mes con sucursal",
     "SELECT s.nombre AS sucursal, strftime('%Y-%m', b.periodo) AS mes, ROUND(SUM(b.monto_total), 2) AS luz "
     "FROM servicios_basicos b JOIN sucursales s ON b.id_sucursal = s.id_sucursal "
     "WHERE b.tipo_servicio = 'Luz' GROUP BY s.nombre, mes"),
]

# Palabras que atan una pregunta a una tabla (nombre de tabla y columnas).
CLAVES_TABLA = {
    "facturacion_clientes": ("factura", "cobro", "cartera", "vencida", "pagada", "total facturado"),
    "empleados": ("empleado", "nomina", "nómina", "salario", "departamento", "ausentismo", "tardanza"),
    "quejas_reclamos": ("reclamo", "queja", "satisfacci", "resoluci"),
    "servicios_basicos": ("luz", "agua", "internet", "servicio basico", "servicio básico"),
    "eventos_mantenimiento": ("mantenimiento", "reparaci", "evento", "horas parado", "parado"),
    "inventario_equipos": ("equipo", "operativo", "reparación", "reparacion"),
    "compras_insumos": ("compra", "proveedor", "insumo"),
    "asistencia_personal": ("asistencia", "tardanza", "falta", "presente"),
    "sucursales": ("sucursal", "ingresos por sucursal"),
    "servicios": ("servicio",),
}


def _fk(contratos: dict) -> list[str]:
    out = []
    for t, spec in contratos.items():
        for c in spec.get("columns", []):
            ref = c.get("references")
            if ref:
                out.append(f"{t}.{c['name']} -> {ref}")
    return out


def esquema_para(contratos: dict, rol: str, pregunta: str = "") -> str:
    """Texto de esquema con todas las columnas no restringidas + valores + llaves + ejemplos."""
    partes: list[str] = []
    for tabla, spec in contratos.items():
        cols = []
        for c in spec.get("columns", []):
            if c.get("classification") == "restricted" and rol != "admin":
                continue
            pedazo = f"{c['name']}:{c.get('type', 'text')}"
            if c.get("allowed"):
                pedazo += " (" + " | ".join(str(x) for x in c["allowed"]) + ")"
            cols.append(pedazo)
        if cols:
            partes.append(f"{tabla}({', '.join(cols)})")
    llaves = _fk(contratos)
    texto = "TABLAS:\n" + "\n".join(partes)
    if llaves:
        texto += "\nLLAVES:\n" + "\n".join(llaves)
    texto += "\nEJEMPLOS:\n" + "\n".join(f'P: {p}\nSQL: {s}' for p, s in EJEMPLOS)
    return texto


def esquema_recortado(contratos: dict, rol: str, pregunta: str = "") -> str:
    """Si el esquema completo es muy largo, elige max 5 tablas por palabras clave."""
    completo = esquema_para(contratos, rol, pregunta)
    if len(completo) <= MAX_INPUT_CHARS:
        return completo
    bajo = (pregunta or "").lower()
    puntos: list[tuple[int, str]] = []
    for tabla in contratos:
        n = 0
        for clave in CLAVES_TABLA.get(tabla, (tabla.replace("_", " "),)):
            if clave in bajo:
                n += 2
        # Columnas que aparecen en la pregunta tambien atan.
        try:
            for c in contratos[tabla]["columns"]:
                if c["name"] in bajo:
                    n += 1
        except KeyError:
            pass
        puntos.append((n, tabla))
    puntos.sort(reverse=True)
    elegidas = [t for n, t in puntos[:5]]
    if not any(n > 0 for n, _ in puntos[:5]):
        elegidas = ["facturacion_clientes", "empleados", "quejas_reclamos", "sucursales", "servicios_basicos"]
        elegidas = [t for t in elegidas if t in contratos][:5]
    recorte = {t: contratos[t] for t in elegidas if t in contratos}
    texto = esquema_para(recorte, rol, pregunta)
    return texto[:MAX_INPUT_CHARS]


def limpia_sql(bruto: str) -> str:
    """Quita comillas de codigo, texto antes/despues del SQL y punto y coma final."""
    import re
    s = (bruto or "").strip()
    # Bloque ```sql ... ``` o ``` ... ```
    m = re.search(r"```(?:sql)?\s*(.*?)```", s, re.S | re.I)
    if m:
        s = m.group(1).strip()
    # Si hay texto antes del SELECT, corta desde el primer SELECT.
    m2 = re.search(r"(?i)\bselect\b", s)
    if m2:
        s = s[m2.start():].strip()
    # Corta texto posterior: queda la primera sentencia.
    if ";" in s:
        s = s.split(";")[0].strip()
    s = s.strip().rstrip(";").strip()
    # Quita comillas invertidas simples sueltas.
    s = s.strip("`").strip()
    return s
