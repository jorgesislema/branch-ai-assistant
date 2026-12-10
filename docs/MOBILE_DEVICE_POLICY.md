# Política de uso de celulares

Versión 0.2 · 2026-12-04 · Aprueba: Gerencia General · Aplica a: todo el personal de todas las sucursales

## 1. Objetivo

Evitar que los datos de clientes y empleados se fotografíen, copien o se vean desde teléfonos sin control.

## 2. Regla general

El personal **no autorizado** no puede:

- Usar el celular en zonas con datos de clientes: recepción, contabilidad, cuarto de redes y oficina de gerencia.
- Entrar a Branch AI Assistant desde un celular o tableta.
- Fotografiar pantallas, documentos o informes de la empresa.

## 3. Quién está autorizado

| Cargo | Puede usar celular en la zona de trabajo | Puede entrar al sistema desde un celular |
| --- | --- | --- |
| Gerente General, Gerente Regional, Subgerente | Sí | Sí, si se autoriza por escrito |
| Técnicos en visita a un cliente | Sí, para llamadas y su trabajo | No |
| Personal de guardia | Sí, para emergencias | No |
| Resto del personal | No; el celular queda en el casillero o en silencio | No |

## 4. Cómo se autoriza

1. El empleado llena el formulario del anexo.
2. Lo firma su jefe directo y lo aprueba la Gerencia.
3. El administrador activa el permiso `mobile_allowed` del usuario en el sistema.
4. Queda en la bitácora con la fecha y quién lo aprobó.

El permiso se revisa cada 6 meses. Se retira al cambiar de cargo, al terminar la relación laboral o por mal uso.

## 5. Cómo se aplica

| Capa | Qué hace | Límite |
| --- | --- | --- |
| Política firmada | Cada empleado firma que la conoce | Depende de que se cumpla |
| Control del sistema | Bloquea el ingreso desde teléfonos sin permiso y lo registra. Estado: **Hecho** — `app/auth_routes.py`; `tests/test_auth.py::test_celular_bloquea_y_registra` | Detecta el teléfono por el tipo de navegador, y eso **se puede falsear**. Es una barrera de aviso, no un control fuerte |
| Red y gestión de dispositivos (MDM) | Red Wi-Fi separada para teléfonos; acceso al sistema solo desde equipos de la empresa | Requiere equipos y configuración de red |

## 6. Excepciones

Las excepciones van por escrito, con un plazo y la firma de la Gerencia. Quedan en un registro.

## 7. Sanciones

El incumplimiento se trata según el reglamento interno de trabajo: primero un llamado de atención por escrito, luego la sanción que corresponda. Si hubo fuga de datos se activa `docs/INCIDENT_RESPONSE.md`.

---

## Anexo: Formulario de autorización

| Campo | |
| --- | --- |
| Nombre del empleado | |
| Cargo y sucursal | |
| Motivo | |
| Uso permitido | ☐ En la zona de trabajo ☐ Ingreso al sistema |
| Desde / hasta | |
| Firma del empleado | |
| Firma del jefe directo | |
| Aprobación de Gerencia | |
| Activado en el sistema por / fecha | |

## Cambios de esta versión

| Fecha | Cambio |
| --- | --- |
| 2026-12-04 | Versión 0.2: control técnico del sistema verificado como Hecho con archivo y prueba; MDM, firmas y sanciones siguen en proceso. |
