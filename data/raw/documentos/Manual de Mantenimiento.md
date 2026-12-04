# Manual de Mantenimiento y Gestión de Incidentes

**Versión:** 1.0  
**Fecha:** 2026-12-03  
**Clasificación:** Uso interno

---

## 1. Objetivo

Establecer procedimientos para el registro, atención y seguimiento de incidentes de infraestructura en las sucursales.

## 2. Tipos de incidentes

| Tipo | Ejemplos | Prioridad base |
|---|---|---|
| Tubería | Fugas, roturas, obstrucciones | Alta si hay fuga activa |
| Eléctrico | Cortocircuitos, fallas de UPS, apagones | Alta o Crítica |
| Internet | Caídas de servicio, lentitud, fallas de router | Media o Alta |
| Mobiliario | Sillas dañadas, puertas, escritorios | Baja |
| Climatización | Fallas de aire acondicionado | Media |
| Seguridad | Fallas de CCTV, alarmas, accesos | Alta |

## 3. Procedimiento ante fuga de tubería

### 3.1 Acciones inmediatas (primeros 10 minutos)

1. Cerrar la llave de paso principal
2. Desconectar equipos eléctricos del área afectada
3. evacuar el área si hay riesgo eléctrico
4. Notificar al gerente de sucursal
5. Tomar fotografías del incidente

### 3.2 Acciones de contención (30 minutos)

1. Colocar señalización de área restringida
2. Contactar proveedor de plomería
3. Trasladar atención al cliente a área alterna
4. Informar a clientes con cita programada

### 3.3 Registro del evento

Registrar en `eventos_mantenimiento` con:
- `tipo_evento`: Tubería
- `categoria`: Emergencia
- `gravedad`: Alta o Crítica
- `horas_parado`: Tiempo real que la sucursal no operó
- `observaciones`: Descripción detallada

### 3.4 Proveedores autorizados

| Proveedor | Especialidad | Contacto |
|---|---|---|
| Plomería Express | Emergencias 24/7 | +593991234567 |
| Plomería Rápida | Reparaciones menores | +593991234568 |
| Hidroservicios | Mantenimiento preventivo | +593991234569 |

## 4. Procedimiento ante falla eléctrica

### 4.1 Acciones inmediatas

1. Verificar si es falla interna o externa
2. Verificar estado del UPS
3. Apagar equipos sensibles de forma ordenada
4. Notificar al gerente
5. Contactar electricista autorizado

### 4.2 Proveedores autorizados

| Proveedor | Especialidad |
|---|---|
| Electricidad 24/7 | Emergencias |
| Electricidad Comercial | Mantenimiento |
| ClimaControl SA | Climatización |

## 5. Procedimiento ante caída de internet

### 5.1 Diagnóstico rápido (15 minutos)

1. Reiniciar router y módem
2. Verificar cables de red
3. Probar con otro dispositivo
4. Contactar al ISP para verificar falla regional
5. Activar enlace de respaldo si existe

### 5.2 Trabajo alternativo

- Usar datos móviles como respaldo
- Atender consultas por WhatsApp
- Reprogramar servicios que requieran conexión estable

## 6. Mantenimiento preventivo programado

| Elemento | Frecuencia | Responsable |
|---|---|---|
| Tanques de agua | Trimestral | Hidroservicios |
| Tablero eléctrico | Semestral | Electricidad Comercial |
| UPS y baterías | Anual | Electricidad 24/7 |
| Aires acondicionados | Trimestral | ClimaControl SA |
| Red y switches | Semestral | TechSoporte |
| Generador | Semestral | Electricidad 24/7 |

## 7. Niveles de gravedad

| Gravedad | Definición | Horas parado típicas |
|---|---|---|
| Baja | No afecta atención al cliente | 0-2 horas |
| Media | Afecta parcialmente la atención | 2-4 horas |
| Alta | Impide atención normal | 4-8 horas |
| Crítica | Paraliza totalmente la sucursal | más de 8 horas |

## 8. Cobertura de seguro

### 8.1 Eventos cubiertos

- Daños por agua a equipos
- Cortocircuitos con daño a equipos
- Robo de equipos
- Daños por desastres naturales

### 8.2 Procedimiento de reclamo al seguro

1. Tomar fotografías del daño
2. Registrar el evento con `cubrimiento_seguro = 1`
3. Contactar al broker de seguros en 24 horas
4. Enviar informe técnico y facturas
5. Hacer seguimiento hasta el reembolso

## 9. Indicadores de mantenimiento

- Horas parado por sucursal (meta: < 10 horas/año)
- Costo de mantenimiento correctivo vs preventivo
- Tiempo medio de reparación (MTTR)
- Porcentaje de eventos cubiertos por seguro