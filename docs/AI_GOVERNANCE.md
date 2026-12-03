# Gobierno de la inteligencia artificial

Versión 0.1 · 2026-12-03 · Responsable: Administrador del sistema · Revisión: cada 3 meses

Este documento dice para qué se usa la IA, qué datos puede ver y quién la controla. Está **alineado con** ISO/IEC 42001:2023, NIST AI RMF 1.0 y OWASP Top 10 for LLM Applications 2025. No es una certificación.

> **Estado.** Cada control dice si está **Hecho**, **Parcial** o **Planeado** (con su tarea). Hoy la IA viene **apagada** (`AI_ENABLED=false` en `.env.example`).

## 1. Para qué se usa

| Uso | Permitido | Quién revisa |
| --- | --- | --- |
| Explicar un gráfico o un KPI ya calculado | Sí | El usuario que pregunta |
| Buscar respuestas en los manuales (RAG) | Sí, citando el manual | El usuario |
| Proponer una consulta SQL de solo lectura | Sí; el servidor la valida antes de ejecutarla | El servidor y el usuario (ve el SQL) |
| Redactar el texto de un informe | Sí, como borrador | Un gerente o admin lo aprueba |

## 2. Prohibido

- Calcular cifras. Los números siempre los calcula el programa.
- Cambiar, borrar o cargar datos.
- Enviar correos o aprobar informes.
- Recibir cédulas, salarios individuales, RUC, correos, teléfonos o nombres de empleados.
- Tomar decisiones sobre personas: despidos, sanciones o sueldos.

## 3. Principios

1. **Una sola puerta.** Toda llamada a un modelo pasa por un solo módulo (`app/ai_gateway.py`).
2. **Datos mínimos.** Solo cifras agregadas y texto sin datos personales.
3. **Humano al mando.** Ningún texto de IA sale de la empresa sin aprobación humana.
4. **Transparencia.** El usuario siempre sabe qué texto escribió una IA.
5. **Se puede apagar.** Un interruptor apaga la IA sin romper el resto del programa.

## 4. Riesgos y controles

| Riesgo (OWASP LLM 2025) | Control | Estado |
| --- | --- | --- |
| Inyección de instrucciones (en el chat o en un manual) | El texto de datos va marcado como no confiable. El SQL solo puede ser SELECT, con lista de tablas permitida, filtro por sucursal, conexión de solo lectura y límite de filas | Planeado (Tareas 15 y 17) |
| Fuga de datos sensibles | Las columnas restringidas nunca se envían. Se ocultan cédulas, correos, teléfonos y RUC antes de enviar y al recibir | Planeado (Tarea 15) |
| Salida insegura | La respuesta se muestra como texto escapado y nunca se ejecuta | Planeado (Tarea 15) |
| Cifras inventadas | Cada número del texto se compara con los números entregados. Si no coincide, se marca "cifra no verificada" | Planeado (Tareas 15 y 18) |
| Agencia excesiva | La IA no tiene acciones: solo devuelve texto o un SQL que el servidor valida | Planeado (Tarea 17) |
| Filtración del prompt del sistema | El prompt no tiene claves ni secretos | Planeado (Tarea 15) |
| Consumo sin límite | Tope de caracteres, de tiempo y de llamadas por usuario por hora | Planeado (Tarea 15) |
| Dependencia del proveedor | Cualquier API compatible con OpenAI, elegida en `.env`. Sin IA el programa sigue funcionando | Parcial (`app/config.py`) |
| Sesgo | La IA no evalúa personas (sección 2) | Hecho (regla de uso) |

## 5. Funciones de NIST AI RMF

| Función | Qué se hace aquí |
| --- | --- |
| Gobernar | Este documento, sus roles y la revisión cada 3 meses |
| Mapear | El registro de sistemas de IA (sección 6) y la tabla de usos |
| Medir | Bitácora de uso, ocultamientos y cifras no verificadas |
| Gestionar | Interruptor, límites y aprobación humana |

## 6. Registro de sistemas de IA

Archivo: `docs/ai_register.json` (Planeado, Tarea 15). Por cada modelo se anota: propósito, proveedor, modelo, datos que recibe, nivel de riesgo, responsable humano y fecha de revisión. El programa no deja usar un modelo que no esté en el registro.

## 7. Proveedores

- Se prefieren modelos gratuitos o muy baratos.
- Antes de usar uno se revisa: dónde guarda los datos, si los usa para entrenar y cuánto tiempo los guarda.
- La clave va solo en `.env`, nunca en el código ni en la bitácora.

## 8. Registro de uso

Por cada llamada se guarda: usuario, propósito, modelo, huella del texto enviado, tamaños, elementos ocultados y resultado. **No se guarda el texto enviado.** Estado: **Planeado** (Tarea 15).

## 9. Cómo apagar la IA

1. Abre el archivo `.env`.
2. Escribe `AI_ENABLED=false`.
3. Reinicia el programa.

Los dashboards, la carga de datos y los informes sin IA siguen funcionando.

## 10. Marco legal

- El Reglamento de IA de la Unión Europea (2024/1689) solo aplica si el programa se usa en la UE o con personas de la UE. Se cree que este uso es de riesgo bajo, porque no decide sobre personas. **Lo debe confirmar un abogado.**
- Los datos personales se rigen por la Ley Orgánica de Protección de Datos Personales de Ecuador. Ver `docs/PRIVACY_LOPDP.md`.

## 11. Revisión

Cada 3 meses, o cuando cambie el modelo, el proveedor o el uso. Se revisan: la bitácora, las cifras no verificadas, los intentos bloqueados y el registro de sistemas.
