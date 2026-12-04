# Catálogo de KPIs

Qué podemos medir con la base de datos actual. Revisado contra los datos el 2026-12-03 (los datos son ficticios).

## Leyenda de disponibilidad

| Símbolo | Significado                                                                                   |
| ------- | --------------------------------------------------------------------------------------------- |
| ✅       | Calculable hoy con los datos ya creados                                                       |
| 🟡      | Calculable con ETL o completando el dataset (asistencia y servicios básicos están en muestra) |
| 🔴      | Falta un dato — se indica qué agregar                                                         |

## Mapa de familias de KPIs

| Familia | KPIs | Pregunta |
| --- | --- | --- |
| A. Financieros | 25 | ¿Ganamos dinero? |
| B. Comerciales | 15 | ¿Qué vendemos? |
| C. Clientes y calidad | 18 | ¿Están felices? |
| D. Operativos | 20 | ¿Funcionamos? |
| E. Utilidades | 14 | ¿Cuánto consumimos? |
| F. Activos | 14 | ¿Qué tenemos? |
| G. Compras | 10 | ¿Compramos bien? |
| H. RRHH y nómina | 18 | ¿Cuánto cuesta el personal? |
| I. Tiempo y asistencia | 16 | ¿El personal cumple? |
| J. Cumplimiento | 8 | ¿Respetamos normas? |
| **Total** | **158** | |

## Parámetros de Ecuador que usan los KPIs

Viven en `app/rules/ecuador.json` y `app/rules/iva.json`, no dentro de las fórmulas. Cambian por año.

| Parámetro | Valor | Desde | Fuente |
| --- | --- | --- | --- |
| IVA tarifa general | 12% | antes de 2024-04-01 | SRI |
| IVA tarifa general | 15% | 2024-04-01 | SRI (Resolución NAC-DGECCGC25-00000006 la mantiene en 2026) |
| SBU 2022 / 2023 / 2024 / 2025 / 2026 | 425 / 450 / 460 / 470 / 482 USD | 1 de enero de cada año | Ministerio del Trabajo (2026: Acuerdo MDT-2025-195) |
| Aporte patronal IESS | 11,15% | | IESS |
| Aporte personal IESS | 9,45% | | IESS |
| Fondos de reserva | 8,33% desde el segundo año | | IESS |
| Hora suplementaria / extraordinaria | +50% / +100% | | Manual de RR.HH. |

> Verificar cada valor con la fuente oficial antes de un informe para un cliente.

# A. Financieros (25)

## A.1. Ingresos

| #  | KPI                    | Fórmula                               | Fuente                   | Estado |
| -- | ---------------------- | ------------------------------------- | ------------------------ | ------ |
| 1  | Ingresos totales       | SUM(subtotal)                         | facturacion_clientes     | ✅      |
| 2  | Ingresos por sucursal  | SUM(subtotal) GROUP BY id_sucursal    | facturacion + sucursales | ✅      |
| 3  | Ingresos por servicio  | SUM(subtotal) GROUP BY id_servicio    | facturacion + servicios  | ✅      |
| 4  | Ingresos por categoría | SUM(subtotal) GROUP BY categoria      | facturacion + servicios  | ✅      |
| 5  | IVA recaudado          | SUM(iva)                              | facturacion_clientes     | ✅      |
| 6  | Ticket promedio        | SUM(subtotal) / COUNT(facturas)       | facturacion_clientes     | ✅      |
| 7  | Crecimiento YoY        | (Año_N − Año_N-1) / Año_N-1 × 100     | facturacion_clientes     | ✅      |
| 8  | Crecimiento MoM        | (Mes_N − Mes_N-1) / Mes_N-1 × 100     | facturacion_clientes     | ✅      |
| 9  | CAGR 5 años            | ((V_final/V_inicial)^(1/4) − 1) × 100 | facturacion_clientes     | ✅      |
| 10 | Ingreso por empleado   | SUM(subtotal) / COUNT(empleados)      | facturacion + empleados  | ✅      |

## A.2. Cobranza

| #  | KPI                    | Fórmula                                            | Fuente               | Estado |
| -- | ---------------------- | -------------------------------------------------- | -------------------- | ------ |
| 11 | Cartera por cobrar     | SUM(total) WHERE estado IN ('Pendiente','Vencida') | facturacion_clientes | ✅      |
| 12 | Cartera vencida        | SUM(total) WHERE estado='Vencida'                  | facturacion_clientes | ✅      |
| 13 | % cartera vencida      | Cartera_vencida / Cartera_total × 100              | facturacion_clientes | ✅      |
| 14 | Días promedio de cobro | AVG(dias_cobro) de facturas pagadas (no es el DSO contable) | facturacion_clientes | ✅      |
| 15 | Tasa de cobro efectivo | COUNT(pagadas) / COUNT(total) × 100                | facturacion_clientes | ✅      |
| 16 | Aging de cartera       | Buckets 0-30 / 31-60 / 61-90 / +90 días            | facturacion_clientes | ✅      |
| 17 | Tasa de anulación      | COUNT(anuladas) / COUNT(total) × 100 — no existe el estado 'Anulada' en los datos | facturacion_clientes | 🔴     |

## A.3. Costos y rentabilidad

| #  | KPI                                | Fórmula                                                     | Fuente                          | Estado |
| -- | ---------------------------------- | ----------------------------------------------------------- | ------------------------------- | ------ |
| 18 | Gastos operativos totales          | Básicos + mantenimiento + insumos + nómina + compensaciones | 5 tablas                        | 🟡     |
| 19 | Estructura de costos               | % de cada rubro sobre total                                 | 5 tablas                        | 🟡     |
| 20 | Utilidad operativa                 | Ingresos − Gastos_operativos                                | 5 tablas                        | 🟡     |
| 21 | Margen operativo %                 | Utilidad / Ingresos × 100                                   | 5 tablas                        | 🟡     |
| 22 | Ratio nómina / ingresos            | Nómina / Ingresos × 100                                     | empleados + facturacion         | ✅      |
| 23 | Ratio servicios básicos / ingresos | Gastos_básicos / Ingresos × 100                             | servicios_basicos + facturacion | 🟡     |
| 24 | Costo por servicio prestado        | Gastos_totales / SUM(cantidad)                              | 5 tablas                        | 🟡     |
| 25 | EBITDA aproximado                  | Utilidad_operativa + Depreciación                           | 5 tablas + inventario           | 🟡     |

> ⚠️ **Advertencia crítica:** con la facturación actual (320 facturas en 5 años) los KPIs 20, 21 y 25 darán **pérdida estructural**. Ver sección final.

# B. Comerciales y de servicios (15)

| #  | KPI                            | Fórmula                                                 | Fuente                          | Estado |
| -- | ------------------------------ | ------------------------------------------------------- | ------------------------------- | ------ |
| 26 | Servicios prestados            | SUM(cantidad)                                           | facturacion_clientes            | ✅      |
| 27 | Mix de servicios               | % unidades por servicio                                 | facturacion_clientes            | ✅      |
| 28 | Servicio más vendido           | MAX(SUM(cantidad))                                      | facturacion_clientes            | ✅      |
| 29 | Precio promedio de venta       | AVG(precio_unitario)                                    | facturacion_clientes            | ✅      |
| 30 | Descuento implícito %          | (precio_base − precio_venta) / precio_base × 100        | facturacion + servicios         | ✅      |
| 31 | Utilización de capacidad       | Servicios_mes / (capacidad_diaria × días_hábiles) × 100 | facturacion + sucursal_servicio | 🟡     |
| 32 | Cobertura de catálogo          | Servicios_ofrecidos / Servicios_activos × 100           | sucursal_servicio               | ✅      |
| 33 | Dispersión de precios          | (MAX(precio_final) − MIN) / AVG × 100                   | sucursal_servicio               | ✅      |
| 34 | Servicios sin demanda          | Servicios activos con 0 facturas                        | servicios + facturacion         | ✅      |
| 35 | Servicios por cliente          | COUNT(DISTINCT id_servicio) / COUNT(DISTINCT cliente)   | facturacion_clientes            | ✅      |
| 36 | Ventas por vendedor            | SUM(subtotal) GROUP BY vendedor_id                      | facturacion + empleados         | ✅      |
| 37 | Cuota interna por sucursal     | Ingresos_sucursal / Ingresos_totales × 100              | facturacion_clientes            | ✅      |
| 38 | Estacionalidad de ventas       | Índice por mes vs promedio anual                        | facturacion_clientes            | ✅      |
| 39 | Concentración Pareto servicios | % servicios que generan 80% ingresos                    | facturacion_clientes            | ✅      |
| 40 | Ticket por categoría           | AVG(subtotal) GROUP BY categoria                        | facturacion + servicios         | ✅      |

# C. Clientes y calidad (18)

## C.1. Satisfacción y reclamos

| #  | KPI                        | Fórmula                                      | Fuente                | Estado |
| -- | -------------------------- | -------------------------------------------- | --------------------- | ------ |
| 41 | CSAT promedio              | AVG(satisfaccion_cliente) escala 1-5, **sin los 0** (0 = sin calificar) | quejas_reclamos       | ✅      |
| 42 | Número de reclamos         | COUNT(*)                                     | quejas_reclamos       | ✅      |
| 43 | Tasa de reclamos           | Reclamos / Servicios_prestados × 100         | quejas + facturacion  | ✅      |
| 44 | % reclamos resueltos       | COUNT(Resuelto+Cerrado) / COUNT(total) × 100 | quejas_reclamos       | ✅      |
| 45 | Backlog de reclamos        | COUNT(estado IN ('Recibido','En proceso'))   | quejas_reclamos       | ✅      |
| 46 | Tiempo medio de resolución | AVG(dias_resolucion)                         | quejas_reclamos       | ✅      |
| 47 | % cumplimiento de SLA      | Reclamos dentro plazo / Total × 100          | quejas + manual (RAG) | 🟡     |
| 48 | Mix de tipos de reclamo    | % por tipo_reclamo                           | quejas_reclamos       | ✅      |
| 49 | Reclamos por canal         | COUNT GROUP BY canal_recepcion               | quejas_reclamos       | ✅      |
| 50 | Reclamos por sucursal      | COUNT GROUP BY id_sucursal                   | quejas_reclamos       | ✅      |
| 51 | Reclamos por servicio      | COUNT GROUP BY id_servicio                   | quejas_reclamos       | ✅      |

## C.2. Costo de la calidad

| #  | KPI                          | Fórmula                                 | Fuente               | Estado |
| -- | ---------------------------- | --------------------------------------- | -------------------- | ------ |
| 52 | Costo total compensaciones   | SUM(costo_compensacion)                 | quejas_reclamos      | ✅      |
| 53 | Costo promedio por reclamo   | AVG(costo_compensacion)                 | quejas_reclamos      | ✅      |
| 54 | Compensaciones / ingresos %  | Compensaciones / Ingresos × 100         | quejas + facturacion | ✅      |
| 55 | % reclamos por falla interna | COUNT(id_evento NOT NULL) / Total × 100 | quejas_reclamos      | ✅      |

## C.3. Base de clientes

| #  | KPI                          | Fórmula                                | Fuente               | Estado |
| -- | ---------------------------- | -------------------------------------- | -------------------- | ------ |
| 56 | Clientes activos             | COUNT(DISTINCT cliente_ruc)            | facturacion_clientes | ✅      |
| 57 | Clientes nuevos por año      | Clientes con primera compra en el año  | facturacion_clientes | ✅      |
| 58 | Concentración top 5 clientes | Ingresos_top5 / Ingresos_totales × 100 | facturacion_clientes | ✅      |

# D. Operativos y mantenimiento (20)

## D.1. Volumen y costo

| #  | KPI                           | Fórmula                               | Fuente                | Estado |
| -- | ----------------------------- | ------------------------------------- | --------------------- | ------ |
| 59 | Número de eventos             | COUNT(*)                              | eventos_mantenimiento | ✅      |
| 60 | Costo total mantenimiento     | SUM(costo_total)                      | eventos_mantenimiento | ✅      |
| 61 | Costo promedio por evento     | AVG(costo_total)                      | eventos_mantenimiento | ✅      |
| 62 | Mix mano de obra / materiales | % de cada componente                  | eventos_mantenimiento | ✅      |
| 63 | Costo por tipo de evento      | SUM(costo_total) GROUP BY tipo_evento | eventos_mantenimiento | ✅      |
| 64 | Costo por sucursal            | SUM(costo_total) GROUP BY id_sucursal | eventos_mantenimiento | ✅      |

## D.2. Disponibilidad

| #  | KPI                        | Fórmula                                              | Fuente                | Estado |
| -- | -------------------------- | ---------------------------------------------------- | --------------------- | ------ |
| 65 | Horas parado totales       | SUM(horas_parado)                                    | eventos_mantenimiento | ✅      |
| 66 | Horas parado por sucursal  | SUM GROUP BY id_sucursal                             | eventos_mantenimiento | ✅      |
| 67 | Disponibilidad operativa % | (Horas_hábiles − Horas_parado) / Horas_hábiles × 100 | eventos + sucursales  | 🟡     |
| 68 | MTTR                       | AVG(fecha_fin − fecha_inicio) en horas               | eventos_mantenimiento | ✅      |
| 69 | MTBF                       | (Horas_operación − Horas_parado) / N_fallas          | eventos + sucursales  | 🟡     |
| 70 | Ingreso perdido estimado   | Horas_parado × (Ingreso_mes / Horas_hábiles_mes)     | eventos + facturacion | 🟡     |

## D.3. Gestión

| #  | KPI                             | Fórmula                                          | Fuente                | Estado |
| -- | ------------------------------- | ------------------------------------------------ | --------------------- | ------ |
| 71 | Ratio preventivo / correctivo   | COUNT(Preventivo) / COUNT(Reparación+Emergencia) | eventos_mantenimiento | ✅      |
| 72 | % eventos emergencia            | COUNT(Emergencia) / Total × 100                  | eventos_mantenimiento | ✅      |
| 73 | % eventos críticos              | COUNT(Crítica) / Total × 100                     | eventos_mantenimiento | ✅      |
| 74 | % cobertura de seguro           | COUNT(cubrimiento_seguro=1) / Total × 100        | eventos_mantenimiento | ✅      |
| 75 | Backlog de eventos              | COUNT(estado <> 'Resuelto') (hoy solo existe 'En proceso') | eventos_mantenimiento | ✅      |
| 76 | Reincidencia                    | Eventos mismo tipo+sucursal en <90 días          | eventos_mantenimiento | ✅      |
| 77 | Gasto por proveedor             | SUM(costo_total) GROUP BY proveedor              | eventos_mantenimiento | ✅      |
| 78 | % eventos que generaron reclamo | Eventos con reclamo / Total × 100                | eventos + quejas      | ✅      |

# E. Servicios básicos / utilidades (14)

| #  | KPI                               | Fórmula                                             | Fuente                         | Estado |
| -- | --------------------------------- | --------------------------------------------------- | ------------------------------ | ------ |
| 79 | Gasto total servicios básicos     | SUM(monto_total)                                    | servicios_basicos              | 🟡     |
| 80 | Gasto por tipo                    | SUM GROUP BY tipo_servicio                          | servicios_basicos              | 🟡     |
| 81 | Gasto por sucursal                | SUM GROUP BY id_sucursal                            | servicios_basicos              | 🟡     |
| 82 | Intensidad energética             | kWh / empleados                                     | servicios_basicos + empleados  | 🟡     |
| 83 | Intensidad hídrica                | m³ / empleados                                      | servicios_basicos + empleados  | 🟡     |
| 84 | Costo por línea celular           | AVG(tarifa_unitaria) WHERE tipo='Telefonía Celular' | servicios_basicos              | 🟡     |
| 85 | Costo por Mbps                    | monto_total / consumo WHERE tipo='Internet'         | servicios_basicos              | 🟡     |
| 86 | Ancho de banda por empleado       | Mbps / empleados                                    | servicios_basicos + empleados  | 🟡     |
| 87 | Inflación tarifaria               | (Tarifa_2026 − Tarifa_2022) / Tarifa_2022 × 100     | servicios_basicos              | 🟡     |
| 88 | Variación consumo MoM %           | (Cons_N − Cons_N-1) / Cons_N-1 × 100                | servicios_basicos              | 🟡     |
| 89 | Meses con consumo anómalo         | COUNT(variación > umbral) 30% agua / 25% luz        | servicios_basicos + manual     | 🟡     |
| 90 | % facturas pagadas                | COUNT(Pagado) / Total × 100 (no hay fecha de vencimiento: "a tiempo" no se puede medir) | servicios_basicos              | 🟡     |
| 91 | Costo guardianía / hora operación | monto_guardianía / horas_operación_mes              | servicios_basicos + sucursales | 🟡     |
| 92 | Ratio celular / fija              | Líneas_celular / Líneas_fijas                       | servicios_basicos              | 🟡     |

# F. Activos e inventario (14)

| #   | KPI                                | Fórmula                                 | Fuente                 | Estado |
| --- | ---------------------------------- | --------------------------------------- | ---------------------- | ------ |
| 93  | Valor inventario (costo histórico) | SUM(costo_compra)                       | inventario_equipos     | ✅      |
| 94  | Depreciación mensual               | SUM(costo_compra / vida_util_meses)     | inventario_equipos     | ✅      |
| 95  | Depreciación acumulada             | SUM(MIN(edad × dep_mensual, costo))     | inventario_equipos     | 🟡     |
| 96  | Valor en libros                    | Costo_histórico − Dep_acumulada         | inventario_equipos     | 🟡     |
| 97  | % equipos fuera de vida útil       | COUNT(edad > vida_util) / Total × 100   | inventario_equipos     | ✅      |
| 98  | Edad promedio del parque           | AVG(meses desde fecha_compra)           | inventario_equipos     | ✅      |
| 99  | % equipos operativos               | COUNT(Operativo) / Total × 100          | inventario_equipos     | ✅      |
| 100 | % en reparación                    | COUNT(En reparación) / Total × 100      | inventario_equipos     | ✅      |
| 101 | % dados de baja                    | COUNT(Dado de baja) / Total × 100       | inventario_equipos     | ✅      |
| 102 | Equipos por empleado               | COUNT(equipos) / COUNT(empleados)       | inventario + empleados | ✅      |
| 103 | Inversión TI por sucursal          | SUM(costo_compra) GROUP BY id_sucursal  | inventario_equipos     | ✅      |
| 104 | Mantenimientos vencidos            | COUNT(proximo_mantenimiento < hoy)      | inventario_equipos     | ✅      |
| 105 | Presupuesto de renovación          | SUM(costo_compra) WHERE fuera_vida_util | inventario_equipos     | ✅      |
| 106 | Concentración por marca            | % equipos por marca                     | inventario_equipos     | ✅      |

# G. Compras y proveedores (10)

| #   | KPI                             | Fórmula                                         | Fuente              | Estado |
| --- | ------------------------------- | ----------------------------------------------- | ------------------- | ------ |
| 107 | Gasto total insumos             | SUM(monto_total)                                | compras_insumos     | ✅      |
| 108 | Gasto por categoría             | SUM GROUP BY categoria                          | compras_insumos     | ✅      |
| 109 | Gasto por proveedor             | SUM GROUP BY proveedor                          | compras_insumos     | ✅      |
| 110 | Concentración top 3 proveedores | Gasto_top3 / Gasto_total × 100                  | compras_insumos     | ✅      |
| 111 | Ticket promedio de compra       | AVG(monto_total)                                | compras_insumos     | ✅      |
| 112 | Inflación de insumos            | (precio_2026 − precio_2022) / precio_2022 × 100 | compras_insumos     | ✅      |
| 113 | Compras pendientes de pago      | SUM(monto_total) WHERE estado='Pendiente'       | compras_insumos     | ✅      |
| 114 | Mix método de pago              | % por metodo_pago                               | compras_insumos     | ✅      |
| 115 | Gasto insumos por empleado      | Gasto_total / COUNT(empleados)                  | compras + empleados | ✅      |
| 116 | DPO (días pago proveedores)     | AVG(fecha_pago − fecha_compra)                  | compras_insumos     | 🔴     |

> 🔴 **KPI 116:** falta la columna `fecha_pago` en `compras_insumos`. Agregarla habilita DPO y ciclo de conversión de efectivo.

# H. RRHH y nómina (18)

## H.1. Estructura

| #   | KPI                        | Fórmula                           | Fuente    | Estado |
| --- | -------------------------- | --------------------------------- | --------- | ------ |
| 117 | Headcount total            | COUNT(*) WHERE estado='Activo'    | empleados | ✅      |
| 118 | Headcount por sucursal     | COUNT GROUP BY id_sucursal        | empleados | ✅      |
| 119 | Headcount por departamento | COUNT GROUP BY departamento       | empleados | ✅      |
| 120 | Span of control            | Empleados / Gerentes              | empleados | ✅      |
| 121 | Antigüedad promedio        | AVG(años desde fecha_ingreso)     | empleados | ✅      |
| 122 | % medio tiempo             | COUNT(Medio tiempo) / Total × 100 | empleados | ✅      |

## H.2. Costos

| #   | KPI                          | Fórmula                                           | Fuente                 | Estado |
| --- | ---------------------------- | ------------------------------------------------- | ---------------------- | ------ |
| 123 | Nómina mensual base          | SUM(salario_base)                                 | empleados              | ✅      |
| 124 | Salario promedio             | AVG(salario_base)                                 | empleados              | ✅      |
| 125 | Brecha salarial              | Salario_gerencia / Salario_operativo              | empleados              | ✅      |
| 126 | Ratio salario / SBU          | salario_base / SBU del año                        | empleados + ecuador.json | ✅      |
| 127 | IESS patronal mensual        | SUM(salario_base) × 0.1115                        | empleados              | ✅      |
| 128 | Provisión décimo tercero     | SUM(salario_base) / 12                            | empleados              | ✅      |
| 129 | Provisión décimo cuarto      | SBU del año / 12 por empleado (proporcional en medio tiempo) | empleados + ecuador.json | ✅      |
| 130 | Provisión fondos de reserva  | SUM(salario WHERE antigüedad>1a) × 0.0833         | empleados              | ✅      |
| 131 | Costo total empresa          | Nómina + IESS + provisiones + extras − descuentos | empleados + asistencia | 🟡     |
| 132 | Factor de carga prestacional | Costo_total / Nómina_base                         | empleados              | 🟡     |
| 133 | Utilidad por empleado        | Utilidad_operativa / Headcount                    | múltiples              | 🟡     |
| 134 | Rotación de personal         | Bajas / Headcount_promedio × 100                  | empleados              | 🔴     |

> 🔴 **KPI 134:** falta `fecha_salida` y `motivo_salida` en `empleados`. Hoy todos están activos desde 2022 → rotación = 0% (no informativo).

# I. Tiempo y asistencia (16)

| #   | KPI                        | Fórmula                                    | Fuente                 | Estado |
| --- | -------------------------- | ------------------------------------------ | ---------------------- | ------ |
| 135 | Días trabajados            | COUNT(horas_trabajadas > 0)                | asistencia_personal    | 🟡     |
| 136 | Horas trabajadas totales   | SUM(horas_trabajadas)                      | asistencia_personal    | 🟡     |
| 137 | Cumplimiento de jornada %  | Horas_trabajadas / Horas_programadas × 100 | asistencia_personal    | 🟡     |
| 138 | Tasa de ausentismo         | Horas_ausencia / Horas_programadas × 100   | asistencia_personal    | 🟡     |
| 139 | Faltas injustificadas      | COUNT(estado='Falta')                      | asistencia_personal    | 🟡     |
| 140 | Tasa de puntualidad        | Días sin tardanza / Días trabajados × 100  | asistencia_personal    | 🟡     |
| 141 | Minutos tardanza promedio  | AVG(minutos_tardanza) WHERE >0             | asistencia_personal    | 🟡     |
| 142 | Horas extra totales        | SUM(horas_extra)                           | asistencia_personal    | 🟡     |
| 143 | Split extra 50% / 100%     | Separar por tipo_jornada                   | asistencia_personal    | 🟡     |
| 144 | Costo de horas extra       | Σ(horas × salario_hora × recargo)          | asistencia + empleados | 🟡     |
| 145 | % horas extra sobre nómina | Costo_extras / Nómina_base × 100           | asistencia + empleados | 🟡     |
| 146 | Días de vacaciones usados  | COUNT(tipo_jornada='Vacaciones')           | asistencia_personal    | 🟡     |
| 147 | Días de reposo médico      | COUNT(tipo_jornada='Reposo Médico')        | asistencia_personal    | 🟡     |
| 148 | Días de maternidad         | COUNT(tipo_jornada='Licencia Maternidad')  | asistencia_personal    | 🟡     |
| 149 | Costo de ausentismo        | Σ(horas_ausencia × salario_hora)           | asistencia + empleados | 🟡     |
| 150 | Índice de Bradford         | S² × D (S=episodios, D=días ausente)       | asistencia_personal    | 🟡     |

> **Índice de Bradford:** detecta ausencias cortas y frecuentes, que dañan más la operación que una ausencia larga. Poco conocido y muy vistoso en una demo.

# J. Cumplimiento normativo (8)

Estos KPIs cruzan **manuales (RAG) + datos (SQL)**. Son los más valiosos para demostrar capacidad híbrida.

| #   | KPI                                   | Fórmula                                 | Fuente                         | Estado |
| --- | ------------------------------------- | --------------------------------------- | ------------------------------ | ------ |
| 151 | Cumplimiento SLA reclamos             | % dentro del plazo del manual           | quejas + manual atención       | 🟡     |
| 152 | Cumplimiento compensaciones           | % dentro del monto autorizado           | quejas + manual atención       | 🟡     |
| 153 | Cumplimiento mantenimiento preventivo | % ejecutado según frecuencia del manual | eventos + manual mantenimiento | 🟡     |
| 154 | Cumplimiento límite horas extra       | % días con ≤4h extra                    | asistencia + manual RRHH       | 🟡     |
| 155 | Cumplimiento salario mínimo           | % empleados con salario ≥ SBU del año (medio tiempo: ≥ SBU/2) | empleados + ecuador.json | ✅      |
| 156 | Exactitud IVA aplicado                | % facturas cuyo iva_porcentaje coincide con iva.json según fecha_emision | facturacion_clientes + iva.json | ✅      |
| 157 | Cumplimiento tolerancia tardanza      | % tardanzas ≤5 min                      | asistencia + manual RRHH       | 🟡     |
| 158 | Brecha meta vs real                   | Valor_real − Meta_del_manual por KPI    | todos + manuales               | 🟡     |

# Top 12 para tu demo

Los que mejor cuentan una historia en 10 minutos:

| Orden | KPI                          | Pregunta que responde     | Por qué impacta                       |
| ----- | ---------------------------- | ------------------------- | ------------------------------------- |
| 1     | Ingresos por sucursal        | ¿Quién vende más?         | Simple, todos lo entienden            |
| 2     | Utilidad operativa           | ¿Ganamos o perdemos?      | El KPI rey del negocio                |
| 3     | Margen operativo %           | ¿Qué tan rentable?        | Compara sucursales de distinto tamaño |
| 4     | Disponibilidad operativa %   | ¿Cuánto tiempo operamos?  | Traduce fallas a negocio              |
| 5     | Horas parado                 | ¿Cuánto tiempo perdimos?  | Concreto y visual                     |
| 6     | CSAT promedio                | ¿Clientes felices?        | Calidad percibida                     |
| 7     | Costo total compensaciones   | ¿Cuánto nos costó fallar? | Dinero real por mala calidad          |
| 8     | Ingreso por empleado         | ¿Somos productivos?       | Eficiencia comparables                |
| 9     | Tasa de ausentismo           | ¿El personal cumple?      | RRHH accionable                       |
| 10    | % equipos fuera de vida útil | ¿Necesitamos invertir?    | Decisión de CAPEX                     |
| 11    | Intensidad energética        | ¿Consumimos de más?       | Sostenibilidad + ahorro               |
| 12    | Cumplimiento SLA             | ¿Respetamos lo prometido? | Híbrido RAG + SQL ⭐                   |

# KPIs que NO podemos calcular (y qué falta)

| KPI deseado                | Dato faltante                       | Solución                            |
| -------------------------- | ----------------------------------- | ----------------------------------- |
| NPS                        | Pregunta 0-10 de recomendación      | Agregar nps_score a quejas_reclamos |
| DPO / Ciclo de caja        | fecha_pago en compras               | Agregar columna                     |
| Rotación de personal       | fecha_salida, motivo_salida         | Agregar columnas                    |
| Ingreso por m²             | metros_cuadrados en sucursales      | Agregar columna                     |
| Margen real por servicio   | Costo directo por servicio          | Crear costos_servicio               |
| CAC (costo adquisición)    | Gasto en marketing                  | Crear gastos_marketing              |
| LTV completo               | Margen por cliente + tasa retención | Depende de margen real              |
| ROI capacitación           | Tabla capacitaciones                | Crear capacitaciones_realizadas     |
| Rotación de stock insumos  | Stock inicial/final                 | Crear stock_insumos                 |
| Conversión de cotizaciones | Tabla cotizaciones                  | Crear cotizaciones                  |
| Saldo vacaciones exacto    | Tabla permisos_licencias            | Crear tabla                         |
| Punto de equilibrio real   | Split costos fijos/variables        | Clasificar en ETL                   |

# 3 advertencias antes de mostrar KPIs a un cliente

## 1\. Escala de facturación irreal

| Concepto                       | Valor actual         |
| ------------------------------ | -------------------- |
| Ingresos 5 años (subtotal, sin IVA) | $183.650             |
| Nómina base (40 empleados)          | $31.950 al mes       |
| Nómina 5 años con beneficios        | ~$2,4 millones (estimado: base × ~1,3) |
| Resultado                           | 🔴 Pérdida de ~$2,2 millones |

**Ningún cliente creerá esto.** Tienes 3 opciones:

| Opción | Acción                                              | Esfuerzo |
| ------ | --------------------------------------------------- | -------- |
| A ⭐    | Escalar facturación ×20 (~6,400 facturas)           | Medio    |
| B      | Reducir personal a 8-10 empleados                   | Bajo     |
| C      | Presentarlo como "empresa en crisis a diagnosticar" | Nulo     |

> Recomendación: **Opción A**. Para que el margen sea positivo, los ingresos deberían pasar los gastos (solo la nómina con beneficios ronda $41.000 al mes). El programa muestra un aviso cuando los ingresos son menos de la mitad de los gastos.

## 2\. Dos datasets están en muestra

| Tabla                        | Filas actuales | Filas necesarias |
| ---------------------------- | -------------- | ---------------- |
| asistencia_personal          | 84 (83 válidas; ids hasta 100) | ~48,000 |
| servicios_basicos            | 54             | 1,770            |

**Sin completarlos, 46 KPIs (marcados 🟡) darán resultados falsos.**

## 3\. Hay errores de tipeo que rompen agrupaciones

`Limpiedad` (17 filas) vs `Limpieza` (6) en la categoría, y `Limpiedad Total` vs `Limpieza Total` en el proveedor de `compras_insumos`. El KPI 108 mostraría **6 categorías en lugar de 5** y el 109 un proveedor de más. El ETL debe avisar y un humano decidir la corrección.

## 4\. Hallazgos al revisar el catálogo contra los datos

| KPI | Qué pasa | Qué hace el programa |
| --- | --- | --- |
| 155 Salario mínimo | 3 conserjes ganan $470. En 2026 el SBU es $482: 2 de tiempo completo quedan por debajo. El de medio tiempo cumple. | Lo marca como incumplimiento en 2026 |
| 156 IVA | 100% correcto: 12% hasta 2024-03-25 y 15% desde 2024-04-12 | Regla `IVA_TARIFA` en cada carga |
| 41 CSAT | Con los 0 da 3,65; sin ellos, 4,06 | Ignora los 0 |
| 17 Anulación | No hay facturas anuladas ni ese estado | Queda 🔴 hasta que exista el estado |
| 126, 129, 155 | El SBU estaba fijo en $470 | Usa el SBU de cada año |

# Resumen ejecutivo

| Familia               | KPIs | ✅ Listos | 🟡 Con ETL | 🔴 Falta dato |
| --------------------- | ---- | -------- | ---------- | ------------- |
| A. Financieros        | 25   | 17       | 7          | 1             |
| B. Comerciales        | 15   | 14       | 1          | 0             |
| C. Clientes y calidad | 18   | 17       | 1          | 0             |
| D. Operativos         | 20   | 17       | 3          | 0             |
| E. Utilidades         | 14   | 0        | 14         | 0             |
| F. Activos            | 14   | 12       | 2          | 0             |
| G. Compras            | 10   | 9        | 0          | 1             |
| H. RRHH               | 18   | 14       | 3          | 1             |
| I. Asistencia         | 16   | 0        | 16         | 0             |
| J. Cumplimiento       | 8    | 2        | 6          | 0             |
| TOTAL                 | 158  | 102      | 53         | 3             |