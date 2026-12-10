# Gobierno de datos

Versión 0.2 · 2026-12-04 · Dueño del documento: Administrador del sistema · Revisión: cada 6 meses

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

| Rol | Qué hace | En el programa | Estado | Archivo | Prueba |
| --- | --- | --- | --- | --- | --- |
| Dueño del dato | Decide qué significa la tabla, quién la ve y cuánto se guarda | Gerente del área | **Hecho** | `app/auth_routes.py` | `tests/test_auth.py` |
| Custodio | Opera la base, las copias y los permisos | Administrador | **Hecho** | `app/auth_routes.py` | `tests/test_auth.py` |
| Analista | Sube datos y prepara informes | Rol `analista` | **Hecho** | `app/auth_routes.py` | `tests/test_auth.py` |
| Consumidor | Lee dashboards e informes | Roles `gerente` y `auditor` | **Hecho** | `app/auth_routes.py` | `tests/test_auth.py` |
| Auditor | Revisa la bitácora y los hallazgos; no modifica datos | Rol `auditor` | **Hecho** | `app/auth_routes.py` | `tests/test_auth.py` |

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

Dueños en el programa (`app/data_governance.json`, pantalla Gobierno): **Parcial** — el archivo y la pantalla existen, pero no hay prueba del campo dueño. Prueba pendiente.

## 4. Clasificación

| Nivel | Qué es | Ejemplos reales de las tablas | Quién lo ve |
| --- | --- | --- | --- |
| Público | Se puede publicar | Nombre de la sucursal, catálogo de servicios | Todos |
| Interno | Solo personal | Estados, categorías, horarios | Todos los usuarios |
| Confidencial | Dato del negocio | Precios, totales, costos de mantenimiento, dirección | Roles con permiso, filtrado por sucursal |
| Restringido | Dato personal o sensible | `cedula`, `salario_base`, `email`, `telefono`, `nombre_completo`, `cliente_ruc`, `cliente_contacto`, `justificacion` | Solo admin. El resto lo ve oculto (ej. `171*****78`) |

La clasificación de cada columna está en `app/contracts.json` (campo `classification`). El enmascarado está en `app/masking.py`. Estado: **Hecho** — `tests/test_governance.py::test_enmascarado_por_rol`, `tests/test_governance.py::test_catalogo_12_tablas`.

## 5. Contratos de datos

- Cada tabla tiene un contrato: columnas, tipo, obligatorio, valores permitidos, mínimos y llaves. Archivo: `app/contracts.json`. **Hecho** — `tests/test_etl.py`.
- Las reglas entre columnas (por ejemplo, total = subtotal + IVA) se revisan en cada carga y viven en `app/rules/business_rules.json`. **Hecho** — `tests/test_etl.py`.
- La tarifa del IVA por fecha vive en `app/rules/iva.json`. Los valores laborales de Ecuador (SBU, IESS) viven en `app/rules/ecuador.json`. **Hecho** — `tests/test_etl.py`.
- **Cambiar un contrato:** lo propone el analista, lo aprueba el dueño del dato y el cambio queda en git con la fecha. Antes de aplicarlo se corren las pruebas.

## 6. Calidad de datos

Cada tabla recibe una nota de 0 a 100 (`app/eda.py`). La nota usa cuatro características de ISO/IEC 25012:

| Característica | Cómo se mide |
| --- | --- |
| Completitud | % de campos obligatorios llenos |
| Exactitud y conformidad | % de celdas que pasan el contrato y las reglas |
| Consistencia | Sin claves repetidas ni llaves rotas; sin valores casi iguales ("Limpiedad" frente a "Limpieza") |
| Actualidad | Días desde el último dato |

Semáforo: 90 o más verde, de 70 a 89 ámbar, menos de 70 rojo. Estado: **Hecho** — `tests/test_eda.py`.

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

Verificado en **Hecho** — `tests/test_etl.py`.

## 7. Carga de datos (ETL)

1. El usuario sube un Excel o CSV.
2. El programa detecta la tabla y revisa cada celda contra el contrato.
3. Muestra un resumen en JSON: filas leídas, correctas, errores con fila y columna.
4. Si hay un solo error, no guarda nada (todo o nada).
5. El usuario confirma. Se guarda el archivo original con su huella (sha256).
6. La carga se puede deshacer.

Estado: **Hecho** — `app/etl_reader.py`, `app/etl_load.py`, `tools/seed.py`, `app/upload_routes.py`; `tests/test_etl.py`, `tests/test_seed.py`, `tests/test_upload.py`.

## 8. Linaje y trazabilidad

Cada fila se puede seguir hasta: el archivo de origen, su huella sha256, quién lo subió y cuándo, y las reparaciones aplicadas. Estado: **Hecho** — `app/governance_routes.py`; `tests/test_governance.py::test_linaje_muestra_carga`.

## 9. Acceso por sucursal

Un gerente ve solo su sucursal. El filtro se aplica en el servidor, en cada consulta, también en el chat y en la exportación a Power BI. Estado: **Hecho** — `app/auth_routes.py` (`branch_scope`); `tests/test_kpis.py::test_gerente_solo_su_sucursal`, `tests/test_powerbi.py::test_gerente_solo_su_sucursal`.

## 10. Retención y borrado

- Los plazos están en la sección 3.
- Una herramienta lista lo que superó los días de retención (`tools/retention.py`). El borrado real lo confirma un admin y queda en la bitácora.
- La bitácora no se borra antes de su propio plazo (730 días por defecto).

Estado: **Parcial** — la herramienta lista pero no borra; no hay prueba automática. El borrado con confirmación y la herramienta de respaldo se construyen en la Tarea 22C.

## 11. Datos de prueba

- `data/raw` y `data/synthetic` son ficticios.
- Si la base tiene datos de prueba (`_meta.test_data` o `upload_log.is_test`), todas las pantallas muestran la franja **DATOS DE PRUEBA** y los informes la llevan en el pie.
- Si un día se cargan datos reales, se descomenta `data/raw/` en `.gitignore` antes.

Estado: **Parcial** — la bandera existe y `tests/test_seed.py` la verifica; falta prueba de que cada pantalla muestra la franja.

## 12. Revisión

El dueño del documento lo revisa cada 6 meses o cuando cambia una tabla, una ley o un rol.

## Diferencias encontradas (código frente a política)

1. La política decía que lo restringido lo ven "el admin y el dueño del dato". El código (`app/masking.py`) solo exceptúa al admin: el dueño del dato lo ve enmascarado como cualquier otro rol. No se cambió la política en silencio: queda anotado para decidir si se amplía el acceso o se corrige el texto.
2. Los dueños del programa (`app/data_governance.json`) usan nombres de rol (`admin`, `gerente`, `analista`), no los cargos de la tabla de la sección 3.
3. Los plazos "verificar con el SRI" y "plazo legal" siguen sin verificar.

## Cambios de esta versión

| Fecha | Cambio |
| --- | --- |
| 2026-12-04 | Versión 0.2: cada control verificado contra el código con archivo y prueba; estados reales (Hecho/Parcial); sección de diferencias. |
