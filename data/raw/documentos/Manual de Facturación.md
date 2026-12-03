# Manual de Facturación y Cobranzas

**Versión:** 1.0  
**Fecha:** 2026-12-03  
**Marco legal:** SRI Ecuador

---

## 1. Tipos de comprobantes

| Tipo | Uso |
|---|---|
| Factura | Ventas con RUC y desglose de IVA |
| Nota de venta | Consumidor final |
| Nota de crédito | Devoluciones y descuentos |
| Nota de débito | Intereses y recargos |

## 2. IVA en Ecuador

### 2.1 Tarifas históricas

| Período | IVA |
|---|---|
| Hasta marzo 2024 | 12% |
| Desde abril 2024 | 15% |

**Regla importante:** El IVA se determina por la fecha de emisión, no por la fecha de pago.

## 3. Estructura de numeración

Formato: `001-001-000000001`

- **001:** Establecimiento (sucursal)
- **001:** Punto de emisión
- **000000001:** Secuencial de 9 dígitos

## 4. Procedimiento de facturación

1. Confirmar servicio prestado
2. Verificar datos del cliente (nombre y RUC)
3. Calcular subtotal
4. Aplicar IVA según fecha
5. Calcular total
6. Emitir comprobante autorizado por SRI
7. Enviar al cliente por email
8. Registrar en `facturacion_clientes`

## 5. Cálculo de valores
subtotal = cantidad × precio_unitario
iva = subtotal × (iva_porcentaje / 100)
total = subtotal + iva


## 6. Plazos de pago

| Tipo de cliente | Plazo |
|---|---|
| Cliente nuevo | Contado |
| Cliente frecuente | 15 días |
| Cliente corporativo | 30 días |
| Cliente institucional | 45 días |

## 7. Estados de factura

| Estado | Definición |
|---|---|
| Emitida | Generada pero no vencida |
| Pagada | Cobro confirmado |
| Pendiente | Dentro del plazo de pago |
| Vencida | Fuera del plazo de pago |
| Anulada | Cancelada antes de cobro |

## 8. Procedimiento de cobranza

### 8.1 Escalamiento por antigüedad

| Días de mora | Acción | Responsable |
|---|---|---|
| 1-15 días | Recordatorio por email | Administrativo |
| 16-30 días | Llamada telefónica | Administrativo |
| 31-60 días | Carta formal de cobro | Gerente |
| 61-90 días | Suspensión de servicio | Gerente |
| Más de 90 días | Cobranza externa | Gerente General |

## 9. Notas de crédito

### 9.1 Cuándo emitirlas

- Error en facturación
- Devolución de servicio
- Descuento posterior a la factura
- Compensación por reclamo

### 9.2 Procedimiento

1. Solicitar autorización al gerente
2. Emitir nota de crédito referenciando la factura
3. Registrar el motivo
4. Enviar al cliente
5. Ajustar el saldo

## 10. Compensaciones por reclamos

Las compensaciones registradas en `quejas_reclamos.costo_compensacion` se procesan así:

| Tipo | Tratamiento |
|---|---|
| Descuento en próxima compra | Nota de crédito |
| Servicio gratis | Factura en $0 con nota interna |
| Devolución de dinero | Egreso de caja |

## 11. Indicadores de facturación

- Días promedio de cobro (meta: < 20 días)
- Cartera vencida (meta: < 5% del total)
- Facturas anuladas (meta: < 1%)
- Ingresos por sucursal y por servicio