# Datos sintéticos de prueba (inventados)

**Esta carpeta es de prueba.** Nombres de clientes, RUC, telefonos y reclamos son inventados. No mezclar con `data/raw`. No usar en informes reales.

Excepciones: precios, servicios, ids de empleados y sucursales vienen de los datos reales, y 12 filas de servicios basicos de 2026-11 se copian tal cual (montos de luz, agua y otros; no tienen datos personales). Los archivos de `malos/` parten de 6 facturas reales con el cliente cambiado.

Generado por `tools/make_test_data.py` (semilla fija: sale igual cada vez).

## Qué hay

- `mensual/AAAA-MM/`: un paquete por mes, de 2026-12 a 2027-12. Subir **en orden** y con modo **upsert**: cada paquete trae filas nuevas y filas viejas que cambiaron de estado (factura pagada, reclamo resuelto, servicio básico pagado).
- `malos/`: archivos con un defecto cada uno y `esperado.json` con la respuesta correcta.
- `esperado_kpis_mensual.csv`: cifras calculadas aparte, solo con filas sintéticas, para comparar con los KPIs del programa.

## Qué pasa cada mes

| Mes | Qué se debe ver |
|---|---|
| 2027-03 | Cuatro emergencias criticas en la sucursal 2: el gasto de mantenimiento sube a $3.358 (un mes normal ronda $200 a $1.000) y las horas paradas a 55,6. |
| 2027-06 | Sube 18% la tarifa de agua y luz en todas las sucursales. El total de servicios basicos sube cerca de 3,5% (de $5.552 a $5.748); se ve claro solo al mirar agua y luz. |
| 2027-08 | Cobranza lenta: muchas facturas emitidas pasan de 35 dias para pagarse. La cartera vencida se ve en 2027-09 (sube de $299 a $2.875), porque una factura vence 30 dias despues de emitida. |
| 2027-10 | Ola de 9 reclamos en la sucursal 3: la satisfaccion promedio baja a 3,0 (normal: 3,7 a 4,6) y las compensaciones suben a $984 (normal: $55 a $240). |
| 2027-11 | Mes de ventas fuerte: el subtotal facturado sube a $5.166 (unos 50% sobre un mes normal). Sirve para probar picos en los graficos. |
| 2026-12 | Actualiza los 12 registros reales de servicios básicos de 2026-11 (de Pendiente a Pagado). El mes real termina el 2026-12-02. |

## Límites

- 2026-12 solo trae datos desde el 2026-12-03.
- Los feriados son aproximados.
- Las cédulas, RUC y teléfonos de los clientes salen de los datos reales o son inventados; no son personas reales.
- No hay datos de empleados nuevos, ni equipos nuevos: esas tablas no cambian.
