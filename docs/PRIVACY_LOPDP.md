# Privacidad y protección de datos personales

Versión 0.1 · 2026-12-03 · Responsable: Gerencia General · Revisión: cada año

Alineado con la Ley Orgánica de Protección de Datos Personales de Ecuador (LOPDP, Registro Oficial 459, 26 de mayo de 2021) y su Reglamento General (Decreto Ejecutivo 904, 2023). La ley es exigible desde mayo de 2023.

> **Aviso.** Los datos de este proyecto son ficticios. Los artículos y plazos exactos de la ley **se deben verificar** en el texto vigente antes de usar este documento con una empresa real. Esto no es asesoría legal.

## 1. Qué datos personales trata el programa

| Datos | De quién | Para qué | Base legal (verificar) | Quién accede | Cuánto se guarda |
| --- | --- | --- | --- | --- | --- |
| Nombre, cédula, correo, teléfono, salario, asistencia | Empleados | Gestión laboral y nómina | Contrato de trabajo y obligación legal | Admin y RR.HH. | Relación laboral + plazo legal |
| Justificaciones de ausencia (pueden incluir salud) | Empleados | Control de asistencia | Obligación legal | Admin y RR.HH. | Igual que arriba |
| Nombre comercial, RUC | Clientes | Facturación | Contrato y obligación tributaria | Contabilidad, gerente de la sucursal | 7 años (verificar con el SRI) |
| Teléfono o correo de contacto | Clientes | Atender reclamos | Contrato | Atención al Cliente | 3 años |

## 2. Reglas

1. Solo se piden los datos necesarios.
2. Los datos restringidos se ven ocultos para quien no los necesita.
3. Ningún dato personal se envía a la IA.
4. Los informes y la exportación a Power BI no llevan datos personales.
5. Cada acceso a datos restringidos queda en la bitácora.

## 3. Derechos de las personas

| Derecho | Cómo se atiende | Herramienta | Estado |
| --- | --- | --- | --- |
| Acceso | Se entrega lo que el sistema guarda de la persona | `tools/dsar.py` | Planeado (Tarea 22C) |
| Rectificación | Se corrige el dato con una carga nueva | Carga de datos | Planeado (Tarea 05) |
| Eliminación | Se borran o anonimizan los datos, salvo los que la ley obliga a guardar | `tools/dsar.py` | Planeado (Tarea 22C) |
| Oposición | Se deja de usar el dato para ese fin | Admin | Proceso manual |
| Portabilidad | Se entrega en CSV | `tools/dsar.py` | Planeado (Tarea 22C) |

Pasos:
1. La persona pide por escrito.
2. Se verifica su identidad.
3. Se responde en el plazo de la ley (verificar el plazo vigente).
4. Se anota en la bitácora.

## 4. Riesgos principales (evaluación de impacto resumida)

| Riesgo | Control |
| --- | --- |
| Fuga de cédulas o salarios | Roles, enmascarado, bitácora y política de celulares |
| Envío de datos a un proveedor de IA | Puerta única de IA que oculta datos personales |
| Copia del archivo de la base | Archivo fuera de git. Brecha conocida: la base no está cifrada. Se recomienda BitLocker |
| Fotos de pantallas | `docs/MOBILE_DEVICE_POLICY.md` |
| Correo enviado a quien no debe | Lista de dominios permitidos y aprobación humana |

## 5. Terceros que pueden recibir datos

| Tercero | Qué recibe | Control |
| --- | --- | --- |
| Proveedor de IA | Cifras agregadas, sin datos personales | `docs/AI_GOVERNANCE.md` |
| Servidor de correo | Informes aprobados | Lista de dominios permitidos |

## 6. Si hay una fuga de datos

1. Se sigue `docs/INCIDENT_RESPONSE.md`.
2. Se avisa a la Superintendencia de Protección de Datos Personales en el plazo de la ley (verificar el plazo vigente).
3. Si la fuga pone en riesgo a las personas, también se les avisa a ellas.

## 7. Otras leyes

El Reglamento General de Protección de Datos de la Unión Europea (2016/679) solo aplica si se tratan datos de personas en la UE. Hoy no se asume. **Lo debe confirmar un abogado.**
