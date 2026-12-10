# Respuesta a incidentes de seguridad

Versión 0.2 · 2026-12-04 · Responsable: Administrador del sistema

Alineado con la función "Responder" y "Recuperar" de NIST CSF 2.0 y con ISO/IEC 27001:2022.

## 1. Qué es un incidente

Cualquier hecho que ponga en riesgo los datos o el programa. Ejemplos:

- Alguien entró con una cuenta que no es suya.
- Se perdió, se copió o se envió un archivo con datos de clientes o empleados.
- La bitácora dice "rota" (`/api/audit/verify`).
- La IA mostró un dato personal.
- Un celular sin permiso intentó entrar varias veces.
- El programa o la base dejaron de funcionar.

## 2. Gravedad

| Gravedad | Ejemplo | Avisar en |
| --- | --- | --- |
| Crítica | Fuga de cédulas o salarios; bitácora rota | 1 hora |
| Alta | Cuenta robada; base caída | 4 horas |
| Media | Intentos repetidos bloqueados | 1 día |
| Baja | Un error sin datos afectados | 1 semana |

## 3. Pasos

1. **Detectar.** Revisar la bitácora y las alertas. Anotar la hora.
2. **Contener.** Desactivar la cuenta afectada. Si hace falta, detener el programa. Apagar la IA si está involucrada.
3. **Guardar evidencia.** Copiar la bitácora y el resultado de `/api/audit/verify` antes de tocar nada.
4. **Eliminar la causa.** Cambiar claves y cerrar el acceso usado.
5. **Recuperar.** Restaurar desde la última copia sana y comprobar los conteos. Las herramientas existen: `tools/backup.py`, `tools/restore.py` y `docs/BACKUP_RESTORE.md`. Estado: **Hecho** — `tests/test_backup.py::test_respaldo_y_restauracion_conteos`.
6. **Aprender.** Escribir qué pasó y qué control se agrega, en menos de 2 semanas.

## 4. Quién avisa a quién

| Quién | Avisa a | Cuándo |
| --- | --- | --- |
| Quien lo detecta | Administrador | De inmediato |
| Administrador | Gerencia General | Según la gravedad |
| Gerencia General | Superintendencia de Protección de Datos Personales, y a las personas afectadas | Si hubo fuga de datos personales, en el plazo de la ley (ver `docs/PRIVACY_LOPDP.md`) |

## 5. Plantilla de reporte

| Campo | |
| --- | --- |
| Fecha y hora de detección | |
| Quién lo detectó | |
| Qué pasó | |
| Datos o sistemas afectados | |
| Gravedad | |
| Acciones tomadas y hora | |
| Evidencia guardada (archivo y huella sha256) | |
| ¿Hubo datos personales? ¿Se avisó a la Superintendencia? | |
| Causa | |
| Mejora acordada y responsable | |

## Cambios de esta versión

| Fecha | Cambio |
| --- | --- |
| 2026-12-04 | Versión 0.2: recuperación con herramientas reales (`tools/backup.py`, `tools/restore.py`, `docs/BACKUP_RESTORE.md`) y prueba; el resto del procedimiento sin cambios. |
