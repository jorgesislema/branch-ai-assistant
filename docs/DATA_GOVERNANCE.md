# Gobierno de datos

Versión 0.1 · 2026-12-03 · Dueño del documento: Administrador del sistema · Revisión: cada 6 meses

Este documento dice qué datos hay, de quién son, quién los ve y cómo se cuida su calidad. Está **alineado con** DAMA-DMBOK2, ISO/IEC 25012 (calidad de datos) e ISO 8000. No es una certificación.

> **Estado.** Esta es la política. Cada control lleva su estado: **Hecho** (existe y tiene prueba), **Parcial** o **Planeado** (con la tarea que lo construye). Lo que no está hecho no se presenta como hecho.

## 1. Principios

1. Cada tabla tiene un dueño que responde por ella.
2. Los números los calcula el programa, nunca la IA.
3. Nada entra a la base sin pasar su contrato de datos.
4. Cada persona ve solo lo que su rol y su sucursal permiten.
5. Todo cambio queda registrado y se puede rastrear hasta el archivo de origen.
6. Los datos de prueba nunca se mezclan en silencio con datos reales.

## 2. Roles

| Rol | Qué hace | En el programa |
| --- | --- | --- |
| Dueño del dato | Decide qué significa la tabla, quién la ve y cuánto se guarda | Gerente del área |
| Custodio | Opera la base, las copias y los permisos | Administrador |
| Analista | Sube datos y prepara informes | Rol `analista` |
| Consumidor | Lee dashboards e informes | Roles `gerente` y `auditor` |
| Auditor | Revisa la bitácora y los hallazgos; no modifica datos | Rol `auditor` |

## 3. Dueños de cada tabla

| Tabla | Dueño | Clasificación más alta | Guardar |
| --- | --- | --- | --- |
| empresas, sucursales | Gerencia General | Interno | Mientras exista la empresa |
| servicios, sucursal_servicio | Gerencia Comercial | Interno | Mientras exista el servicio |
| facturacion_clientes | Contabilidad | Restringido (RUC del cliente) | 7 años (*verificar con el SRI*) |
| compras_insumos | Contabilidad | Confidencial | 7 años (*verificar con el SRI*) |
| servicios_basicos | Administración | Confidencial | 5 años |
| eventos_mantenimiento, inventario_equipos | Operaciones | Confidencial | Vida del equipo + 2 años |
| quejas_reclamos | Atención al Cliente | Restringido (contacto del cliente) | 3 años |
| empleados, asistencia_personal | Recursos Humanos | Restringido (cédula, salario) | Relación laboral + plazo legal (*verificar*) |

## 4. Clasificación

| Nivel | Qué es | Ejemplos reales de las tablas | Quién lo ve |
| --- | --- | --- | --- |
| Público | Se puede publicar | Nombre de la sucursal, catálogo de servicios | Todos |
| Interno | Solo personal | Estados, categorías, horarios | Todos los usuarios |
| Confidencial | Dato del negocio | Precios, totales, costos de mantenimiento, dirección | Roles con permiso, filtrado por sucursal |
| Restringido | Dato personal o sensible | `cedula`, `salario_base`, `email`, `telefono`, `nombre_completo`, `cliente_ruc`, `cliente_contacto`, `justificacion` | Solo admin y el dueño del dato. El resto lo ve oculto (ej. `171*****78`) |

La clasificación de cada columna está en `app/contracts.json` (campo `classification`). Estado: **Parcial** (el archivo existe; el enmascarado se construye en la Tarea 07).

## 5. Contratos de datos

- Cada tabla tiene un contrato: columnas, tipo, obligatorio, valores permitidos, mínimos y llaves. Archivo: `app/contracts.json`. **Hecho** (borrador).
- Las reglas entre columnas (por ejemplo, total = subtotal + IVA) se revisan en cada carga. **Hecho** (borrador en `app/contracts.py`).
- La tarifa del IVA por fecha vive en `app/rules/iva.json`. Los valores laborales de Ecuador (SBU, IESS) viven en `app/rules/ecuador.json`. **Hecho.**
- **Cambiar un contrato:** lo propone el analista, lo aprueba el dueño del dato y el cambio queda en git con la fecha. Antes de aplicarlo se corren las pruebas.

## 6. Calidad de datos

Cada tabla recibe una nota de 0 a 100. La nota usa cuatro características de ISO/IEC 25012:

| Característica | Cómo se mide |
| --- | --- |
| Completitud | % de campos obligatorios llenos |
| Exactitud y conformidad | % de celdas que pasan el contrato y las reglas |
| Consistencia | Sin claves repetidas ni llaves rotas; sin valores casi iguales ("Limpiedad" frente a "Limpieza") |
| Actualidad | Días desde el último dato |

Semáforo: 90 o más verde, de 70 a 89 ámbar, menos de 70 rojo. Estado: **Planeado** (Tarea 06).

### Defectos conocidos de los datos de ejemplo

| Defecto | Qué hace el programa |
| --- | --- |
| Id 54 repetido en asistencia | Rechaza la segunda fila y la deja en cuarentena |
| Filas con comas o celdas de más (servicios y servicios básicos) | Repara y avisa |
| `personal_baja.csv` sin títulos | Lo carga en asistencia |
| "Limpiedad" frente a "Limpieza" | Avisa; un humano decide |
| 2 clientes con dos RUC | Avisa |
| Satisfacción 0 = sin calificar | Los KPIs ignoran el 0 |
| Pocos meses en servicios básicos, compras y asistencia | Los gráficos dicen "Sin datos" |
| Ingresos bajos frente a la nómina | Aviso de ingresos incompletos |

## 7. Carga de datos (ETL)

1. El usuario sube un Excel o CSV.
2. El programa detecta la tabla y revisa cada celda contra el contrato.
3. Muestra un resumen en JSON: filas leídas, correctas, errores con fila y columna.
4. Si hay un solo error, no guarda nada (todo o nada).
5. El usuario confirma. Se guarda el archivo original con su huella (sha256).
6. La carga se puede deshacer.

Estado: **Planeado** (Tareas 02, 03 y 05). La revisión de celdas ya existe en borrador.

## 8. Linaje y trazabilidad

Cada fila se puede seguir hasta: el archivo de origen, su huella sha256, quién lo subió y cuándo, y las reparaciones aplicadas. Estado: **Planeado** (Tareas 05 y 07).

## 9. Acceso por sucursal

Un gerente ve solo su sucursal. El filtro se aplica en el servidor, en cada consulta, también en el chat y en la exportación a Power BI. Estado: **Planeado** (Tarea 04A).

## 10. Retención y borrado

- Los plazos están en la sección 3.
- Una herramienta lista lo que pasó su plazo. El borrado lo confirma un admin y queda en la bitácora.
- La bitácora no se borra antes de su propio plazo (730 días por defecto).

Estado: **Planeado** (Tareas 07 y 22C).

## 11. Datos de prueba

- `data/raw` y `data/synthetic` son ficticios.
- Si la base tiene datos de prueba, todas las pantallas muestran la franja **DATOS DE PRUEBA** y los informes la llevan en el pie.
- Si un día se cargan datos reales, se descomenta `data/raw/` en `.gitignore` antes.

## 12. Revisión

El dueño del documento lo revisa cada 6 meses o cuando cambia una tabla, una ley o un rol.
