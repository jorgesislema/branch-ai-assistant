# Gobierno de la inteligencia artificial

Versión 0.2 · 2026-12-04 · Responsable: Administrador del sistema · Revisión: cada 3 meses

Este documento dice para qué se usa la IA, qué datos puede ver y quién la controla. Está **alineado con** ISO/IEC 42001:2023, NIST AI RMF 1.0 y OWASP Top 10 for LLM Applications 2025. No es una certificación.

> **Estado.** Cada control dice si está **Hecho**, **Parcial** o **Planeado** (con su tarea). Hoy la IA viene **apagada** (`AI_ENABLED=false` en `.env` y en `.env.example`).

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
4. **Transparencia.** El usuario siempre sabe qué texto escribió una IA. Estado: **Parcial** — el chat muestra el SQL ejecutado (`tests/test_chat.py`), pero el texto redactado aún no lleva etiqueta; la etiqueta llega en la Tarea 24C.
5. **Se puede apagar.** Un interruptor apaga la IA sin romper el resto del programa. Estado: **Hecho** — `app/ai_gateway.py`; `tests/test_ia.py::test_apagada_no_llama`.

## 4. Riesgos y controles

| Riesgo (OWASP LLM 2025) | Control | Estado | Archivo | Prueba |
| --- | --- | --- | --- | --- |
| Inyección de instrucciones (en el chat o en un manual) | El texto de datos va marcado como no confiable. El SQL solo puede ser SELECT, con lista de tablas permitida, filtro por sucursal, conexión de solo lectura y límite de filas | **Hecho** | `app/ai_gateway.py`, `app/chat_routes.py` | `tests/test_ia.py::test_inyeccion_no_altera_reglas`, `tests/test_chat.py::test_rechazos_y_scope` |
| Fuga de datos sensibles | Las columnas restringidas nunca se envían. Se ocultan cédulas, correos, teléfonos y RUC antes de enviar y al recibir | **Hecho** | `app/ai_gateway.py` | `tests/test_ia.py::test_pii_no_sale` |
| Salida insegura | La respuesta se muestra como texto escapado y nunca se ejecuta | **Hecho** | `app/ai_gateway.py` | `tests/test_ia.py::test_cordura_de_salida` |
| Cifras inventadas | Cada número del texto se compara con los números entregados. Si no coincide, se marca "cifra no verificada" | **Hecho** | `app/ai_gateway.py` | `tests/test_ia.py::test_cifra_inventada_se_marca` |
| Agencia excesiva | La IA no tiene acciones: solo devuelve texto o un SQL que el servidor valida | **Hecho** | `app/chat_routes.py` | `tests/test_chat.py::test_rechazos_y_scope` |
| Filtración del prompt del sistema | El prompt no tiene claves ni secretos | **Hecho** | `app/ai_gateway.py`, `app/prompts/sistema_v1.md` | `tests/test_ia.py::test_controles_etiquetados` |
| Consumo sin límite | Tope de caracteres, de tiempo y de llamadas por usuario por hora | **Hecho** | `app/ai_gateway.py` | `tests/test_ia.py::test_limite_por_hora` |
| Dependencia del proveedor | Cualquier API compatible con OpenAI, elegida en `.env`. Sin IA el programa sigue funcionando | **Hecho** | `app/config.py` | `tests/test_ia.py::test_apagada_no_llama`, `tests/test_ia.py::test_modelo_no_registrado_falla` |
| Sesgo | La IA no evalúa personas (sección 2) | **Parcial** | Regla de uso (sin prueba automática) | Sin prueba: no es Hecho hasta tenerla |

## 5. Funciones de NIST AI RMF

| Función | Qué se hace aquí |
| --- | --- |
| Gobernar | Este documento, sus roles y la revisión cada 3 meses |
| Mapear | El registro de sistemas de IA (sección 6) y la tabla de usos |
| Medir | Bitácora de uso, ocultamientos y cifras no verificadas (`ai_usage_log`; `tests/test_ia.py::test_pii_no_sale`) |
| Gestionar | Interruptor, límites y aprobación humana |

## 6. Registro de sistemas de IA

Archivo: `docs/ai_register.json`. Por cada modelo se anota: propósito, proveedor, modelo, datos que recibe, nivel de riesgo, responsable humano y fecha de revisión. El programa no deja usar un modelo que no esté en el registro. Estado: **Hecho** — `tests/test_ia.py::test_modelo_no_registrado_falla`. Modelo configurado: `sensenova-6.8-flash-lite` (de `.env`), revisión 2026-12-04.

## 7. Proveedores

- Se prefieren modelos gratuitos o muy baratos.
- Antes de usar uno se revisa: dónde guarda los datos, si los usa para entrenar y cuánto tiempo los guarda.
- La clave va solo en `.env`, nunca en el código ni en la bitácora.

## 8. Registro de uso

Por cada llamada se guarda: usuario, propósito, modelo, huella del texto enviado, tamaños, elementos ocultados y resultado. **No se guarda el contenido del prompt.** Estado: **Hecho** — `app/ai_gateway.py`; `tests/test_ia.py::test_pii_no_sale`.

## 9. Cómo apagar la IA

1. Abre el archivo `.env`.
2. Escribe `AI_ENABLED=false`.
3. Reinicia el programa.

Los dashboards, la carga de datos y los informes sin IA siguen funcionando.

## 10. Marco legal

- El Reglamento de IA de la Unión Europea (2024/1689) solo aplica si el programa se usa en la UE o con personas de la UE. Se cree que este uso es de riesgo bajo, porque no decide sobre personas. **Lo debe confirmar un abogado.**
- Los datos personales se rigen por la Ley Orgánica de Protección de Datos Personales de Ecuador. Ver `docs/PRIVACY_LOPDP.md`.

## 11. Revisión

Cada 3 meses, o cuando cambie el modelo, el proveedor o el uso. Se revisan: la bitácora, las cifras no verificadas, los intentos bloqueados y el registro de sistemas. Primera revisión registrada: 2026-12-04.

## Diferencias encontradas (código frente a política)

1. Transparencia parcial: el chat publica el SQL ("Ver consulta"), pero el texto redactado por la IA aún no lleva la marca "Escrito por IA". Llega en la Tarea 24C; no se marcó Hecho.
2. Sesgo: es una regla de uso sin prueba automática. Queda Parcial hasta tener una prueba que la compruebe.
3. La revisión trimestral del registro empieza hoy (2026-12-04); no hay revisiones anteriores que mostrar.

## Cambios de esta versión

| Fecha | Cambio |
| --- | --- |
| 2026-12-04 | Versión 0.2: cada control verificado contra el código con archivo y prueba; estados reales (Hecho/Parcial); registro con modelo real; sección de diferencias. |
