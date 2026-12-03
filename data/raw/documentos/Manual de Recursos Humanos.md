# Manual de Recursos Humanos
## Políticas de Personal

**Versión:** 1.0  
**Fecha:** 2026-12-03  
**Marco legal:** Código del Trabajo de Ecuador

---

## 1. Jornada laboral

### 1.1 Jornada ordinaria

- **Horas diarias:** 8 horas
- **Horas semanales:** 40 horas
- **Días laborables:** Lunes a Viernes (Lunes a Sábado en Guayaquil Puerto)
- **Tiempo de almuerzo:** 60 minutos (no cuenta como tiempo trabajado)

### 1.2 Horarios por sucursal

| Sucursal | Entrada | Salida | Almuerzo |
|---|---|---|---|
| Quito Norte | 08:00 | 17:00 | 13:00-14:00 |
| Guayaquil Centro | 08:00 | 17:00 | 13:00-14:00 |
| Cuenca | 09:00 | 18:00 | 13:00-14:00 |
| Guayaquil Puerto | 07:00 | 19:00 | 12:00-13:00 |
| Manta | 08:00 | 17:00 | 13:00-14:00 |

**Nota:** Guayaquil Puerto opera 12 horas, pero el personal trabaja en turnos de 8 horas.

## 2. Registro de asistencia

### 2.1 Obligaciones del empleado

1. Marcar entrada al llegar
2. Marcar inicio y fin de almuerzo
3. Marcar salida al final de la jornada
4. Reportar novedades al supervisor

### 2.2 Tolerancia de tardanza

- **Tolerancia:** 5 minutos
- **Tardanza leve:** 6-15 minutos
- **Tardanza grave:** más de 15 minutos
- 3 tardanzas graves en un mes generan llamado de atención

## 3. Horas extra y suplementarias

### 3.1 Definiciones legales (Ecuador)

| Tipo | Horario | Recargo | Límite |
|---|---|---|---|
| Horas suplementarias | Después de jornada hasta 24:00 | 50% | 4 horas/día, 12/semana |
| Horas extraordinarias | 24:00-06:00, fines de semana, feriados | 100% | Mismo límite |

### 3.2 Procedimiento

1. Supervisor autoriza horas extra por escrito
2. Empleado registra en asistencia
3. Se calcula el valor con el recargo correspondiente
4. Se paga en el rol de pagos del mes

### 3.3 Cálculo del valor
Valor hora normal = salario_base / 240
Hora suplementaria (50%) = valor_hora_normal × 1.5
Hora extraordinaria (100%) = valor_hora_normal × 2.0


## 4. Vacaciones

### 4.1 Derecho legal

- **15 días laborables** por cada año trabajado
- Después de 5 años: 1 día adicional por año de antigüedad
- El empleado puede acumular hasta 3 años

### 4.2 Procedimiento de solicitud

1. Solicitar con 15 días de anticipación
2. Supervisor verifica cobertura del área
3. Gerente aprueba o rechaza
4. Se registra en `permisos_licencias`
5. Se generan registros diarios en `asistencia_personal`

### 4.3 Cálculo de vacaciones
Valor vacaciones = (salario_base / 30) × días de vacaciones


## 5. Licencia de maternidad

### 5.1 Derecho legal (Ecuador)

- **12 semanas** de licencia remunerada (84 días)
- 2 semanas antes del parto y 10 semanas después
- **Licencia de paternidad:** 10 días
- **Lactancia:** 12 meses con jornada reducida de 6 horas

### 5.2 Procedimiento

1. Presentar certificado médico
2. Registrar licencia en `permisos_licencias`
3. IESS cubre el subsidio después de los primeros días
4. Se genera registro diario con `tipo_jornada = Licencia Maternidad`

## 6. Reposo médico y enfermedad

### 6.1 Procedimiento

1. Empleado notifica antes de su hora de entrada
2. Presenta certificado médico IESS
3. Se registra como `Reposo Médico`
4. Los primeros 3 días los paga el empleador (50%)
5. Del día 4 al 8 IESS cubre subsidio

### 6.2 Certificado médico

Debe incluir:
- Nombre del empleado
- Diagnóstico (puede ser confidencial)
- Días de reposo indicados
- Firma y sello del médico

## 7. Permisos

| Tipo | Duración | Pagado | Requisito |
|---|---|---|---|
| Trámite personal | Hasta 4 horas | Sí | Solicitud previa |
| Cita médica | Hasta 4 horas | Sí | Certificado de asistencia |
| Calamidad doméstica | Hasta 3 días | Sí | Justificación |
| Matrimonio | 3 días | Sí | Registro civil |
| Fallecimiento familiar | 3 días | Sí | Certificado |

## 8. Faltas injustificadas

### 8.1 Consecuencias

| Faltas en el mes | Consecuencia |
|---|---|
| 1 falta | Descuento del día |
| 2 faltas | Descuento + llamado de atención escrito |
| 3 faltas | Suspensión de 1 día |
| Más de 3 | Proceso de visto bueno |

### 8.2 Descuento por falta
Descuento por día = salario_base / 30


## 9. Décimos y beneficios

### 9.1 Décimo tercero (bono navideño)

- Equivalente a 1 sueldo mensual
- Se paga hasta el 24 de diciembre
- Cálculo: total ganado en el año / 12

### 9.2 Décimo cuarto (bono escolar)

- 1 Salario Básico Unificado (SBU)
- Se paga hasta el 15 de marzo (Costa) y 15 de agosto (Sierra)
- Para 2026: $470

### 9.3 Fondos de reserva

- 8.33% del salario
- Se paga después del primer año de trabajo
- Mensual o acumulado según elección del empleado

### 9.4 Aporte al IESS

| Concepto | Porcentaje | Quién paga |
|---|---|---|
| Aporte personal | 9.45% | Empleado (descuento) |
| Aporte patronal | 11.15% | Empleador |

## 10. Indicadores de RRHH

- Ausentismo (meta: < 3%)
- Puntualidad (meta: > 95%)
- Rotación de personal (meta: < 10% anual)
- Costo de horas extra (meta: < 5% de nómina)