# Catálogo de Preguntas del Chatbot
## Sistema de Consulta Empresarial con IA + RAG + SQLite

**Versión:** 1.0  
**Fecha:** 2026-12-03  
**Total de preguntas:** 200  
**Propósito:** Batería de pruebas, documentación y demostración a clientes

---

## 📊 Estructura del catálogo

Cada pregunta incluye:
- **Nivel:** Básico 🟢 | Intermedio 🟡 | Avanzado 🔴
- **Fuente:** Tabla o manual que responde la pregunta
- **Tipo:** Consulta simple | Agregación | Análisis | Política

---

## 1️⃣ EMPRESA Y SUCURSALES (20 preguntas)

### Nivel Básico 🟢

1. ¿Cuántas empresas hay registradas?
   - Fuente: `empresa`
   - Tipo: Agregación

2. ¿Cuáles son los nombres de las empresas?
   - Fuente: `empresa`
   - Tipo: Consulta simple

3. ¿Qué empresas están activas?
   - Fuente: `empresa`
   - Tipo: Consulta con filtro

4. ¿Cuántas sucursales tiene cada empresa?
   - Fuente: `empresa` + `sucursales`
   - Tipo: Agregación con JOIN

5. ¿En qué ciudades hay sucursales activas?
   - Fuente: `sucursales`
   - Tipo: Consulta con filtro

6. ¿Cuál es el WhatsApp de la sucursal de Quito Norte?
   - Fuente: `sucursales`
   - Tipo: Consulta simple

7. ¿Cuál es el horario de atención de Manta?
   - Fuente: `sucursales` o Manual de Operaciones
   - Tipo: Consulta simple

8. ¿Cuál es la dirección de la sucursal de Cuenca?
   - Fuente: `sucursales`
   - Tipo: Consulta simple

9. ¿Qué sucursales están inactivas?
   - Fuente: `sucursales`
   - Tipo: Consulta con filtro

10. ¿Cuál es el teléfono de la sucursal de Guayaquil Puerto?
    - Fuente: `sucursales`
    - Tipo: Consulta simple

### Nivel Intermedio 🟡

11. ¿Qué empresa tiene más sucursales activas?
    - Fuente: `empresa` + `sucursales`
    - Tipo: Agregación con JOIN

12. ¿Cuántas sucursales hay por provincia?
    - Fuente: `sucursales`
    - Tipo: Agregación

13. ¿Qué sucursales activas abren los sábados?
    - Fuente: `sucursales`
    - Tipo: Consulta con filtro de texto

14. ¿Cuál es la sucursal más al norte del país?
    - Fuente: `sucursales` (latitud)
    - Tipo: Análisis geográfico

15. ¿Qué sucursal está más cerca de Guayaquil Puerto?
    - Fuente: `sucursales` (latitud, longitud)
    - Tipo: Análisis geográfico

### Nivel Avanzado 🔴

16. Si tengo que atender un cliente en Loja, ¿cuál es la sucursal activa más cercana?
    - Fuente: `sucursales` (latitud, longitud)
    - Tipo: Análisis geográfico

17. ¿Qué porcentaje de sucursales del grupo está activo?
    - Fuente: `empresa` + `sucursales`
    - Tipo: Análisis de porcentaje

18. ¿Cuál es la cobertura geográfica del grupo empresarial?
    - Fuente: `sucursales`
    - Tipo: Análisis geográfico

19. ¿Cuántas empresas inactivas tienen sucursales sin servicios asignados?
    - Fuente: `empresa` + `sucursales` + `sucursal_servicio`
    - Tipo: Análisis multi-tabla

20. ¿Qué sucursales activas no tienen guardianía contratada?
    - Fuente: `sucursales` + `simulacion_servicios_basicos`
    - Tipo: Análisis multi-tabla

---

## 2️⃣ SERVICIOS OFRECIDOS (20 preguntas)

### Nivel Básico 🟢

21. ¿Qué servicios ofrece la empresa?
    - Fuente: `servicios`
    - Tipo: Consulta simple

22. ¿Cuánto cuesta el soporte técnico remoto?
    - Fuente: `servicios` o `sucursal_servicio`
    - Tipo: Consulta simple

23. ¿Cuántos servicios activos hay?
    - Fuente: `servicios`
    - Tipo: Agregación

24. ¿Qué servicios están inactivos?
    - Fuente: `servicios`
    - Tipo: Consulta con filtro

25. ¿Qué servicios pertenecen a la categoría Soporte?
    - Fuente: `servicios`
    - Tipo: Consulta con filtro

26. ¿Cuánto dura el mantenimiento preventivo de PC?
    - Fuente: `servicios`
    - Tipo: Consulta simple

27. ¿Cuál es el servicio más barato?
    - Fuente: `servicios`
    - Tipo: Agregación (MIN)

28. ¿Cuál es el servicio más caro?
    - Fuente: `servicios`
    - Tipo: Agregación (MAX)

29. ¿Qué servicios se cobran por hora?
    - Fuente: `servicios`
    - Tipo: Consulta con filtro

30. ¿Cuánto cuesta capacitar a 5 personas en Office?
    - Fuente: `servicios`
    - Tipo: Cálculo simple

### Nivel Intermedio 🟡

31. ¿Qué servicios ofrece la sucursal de Quito Norte?
    - Fuente: `sucursal_servicio` + `servicios`
    - Tipo: Consulta con JOIN

32. ¿En qué sucursales puedo tomar el Curso Básico de Office?
    - Fuente: `sucursal_servicio` + `servicios` + `sucursales`
    - Tipo: Consulta multi-tabla

33. ¿Dónde es más barato el backup y recuperación?
    - Fuente: `sucursal_servicio` + `sucursales`
    - Tipo: Comparación

34. ¿Qué servicios requieren reserva previa?
    - Fuente: `sucursal_servicio`
    - Tipo: Consulta con filtro

35. ¿Cuál sucursal ofrece más servicios?
    - Fuente: `sucursal_servicio`
    - Tipo: Agregación

36. ¿Cuánto cuesta el mantenimiento preventivo en cada sucursal?
    - Fuente: `sucursal_servicio` + `sucursales`
    - Tipo: Comparación

37. ¿Qué servicios tienen capacidad diaria mayor a 10?
    - Fuente: `sucursal_servicio`
    - Tipo: Consulta con filtro

38. ¿Cuál es el precio promedio de los servicios por categoría?
    - Fuente: `servicios`
    - Tipo: Agregación

39. ¿Qué servicios no se ofrecen en ninguna sucursal activa?
    - Fuente: `servicios` + `sucursal_servicio`
    - Tipo: Anti-JOIN

40. ¿Cuánto cuesta una auditoría de seguridad en Quito vs Cuenca?
    - Fuente: `sucursal_servicio` + `sucursales`
    - Tipo: Comparación

### Nivel Avanzado 🔴

41. Si compro 3 mantenimientos, 2 instalaciones de software y 1 auditoría en Quito, ¿cuánto pago?
    - Fuente: `sucursal_servicio`
    - Tipo: Cálculo multi-servicio

42. ¿Qué sucursal me conviene más para capacitaciones masivas?
    - Fuente: `sucursal_servicio` (capacidad_diaria, precio_final)
    - Tipo: Análisis de optimización

43. ¿Cuál es la diferencia porcentual de precios entre sucursales?
    - Fuente: `sucursal_servicio`
    - Tipo: Análisis comparativo

44. ¿Qué servicios tienen lista de espera implícita por alta demanda?
    - Fuente: `sucursal_servicio` + `quejas_reclamos`
    - Tipo: Análisis de correlación

45. ¿Cuál es el ticket promedio por servicio y sucursal?
    - Fuente: `facturacion_clientes`
    - Tipo: Análisis de negocio

---

## 3️⃣ SERVICIOS BÁSICOS / GASTOS OPERATIVOS (25 preguntas)

### Nivel Básico 🟢

46. ¿Cuánto pagamos de luz en total?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Agregación (SUM)

47. ¿Cuánto gastamos en agua este mes?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Agregación con filtro

48. ¿Cuántas líneas celulares tiene Quito Norte?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Consulta simple

49. ¿Cuánto cuesta la guardianía en Manta?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Consulta simple

50. ¿Hay facturas de servicios básicos pendientes de pago?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Consulta con filtro

51. ¿Cuánto pagamos de internet en 2025?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Agregación con filtro

52. ¿Qué servicios básicos consume la empresa?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Consulta DISTINCT

53. ¿Cuál fue el consumo de agua de Cuenca en junio 2024?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Consulta simple

54. ¿Cuántas facturas de servicios básicos están canceladas?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Agregación con filtro

55. ¿Cuánto gastamos en telefonía fija en total?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Agregación

### Nivel Intermedio 🟡

56. ¿Cuál sucursal gasta más en luz?
    - Fuente: `simulacion_servicios_basicos` + `sucursales`
    - Tipo: Agregación con JOIN

57. ¿Cuál sucursal gasta más en guardianía?
    - Fuente: `simulacion_servicios_basicos` + `sucursales`
    - Tipo: Agregación con JOIN

58. ¿Cuánto aumentó el precio del agua de 2022 a 2026?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Análisis temporal

59. ¿Cómo evolucionó el gasto de luz por año?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Serie temporal

60. ¿Cuál fue el mes con mayor gasto en servicios básicos?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Agregación temporal

61. ¿Cuál es el gasto promedio mensual por sucursal?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Agregación

62. ¿Qué servicio básico representa el mayor porcentaje del gasto?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Análisis de composición

63. ¿Qué sucursal tiene mayor consumo de electricidad por empleado?
    - Fuente: `simulacion_servicios_basicos` + `empleados`
    - Tipo: Análisis de eficiencia

64. ¿Cuánto gastamos en servicios básicos vs ingresos?
    - Fuente: `simulacion_servicios_basicos` + `facturacion_clientes`
    - Tipo: Análisis financiero

65. ¿Hay algún mes con consumo anormal de agua?
    - Fuente: `simulacion_servicios_basicos` + `eventos_mantenimiento`
    - Tipo: Detección de anomalías

### Nivel Avanzado 🔴

66. ¿Qué sucursal es más eficiente energéticamente?
    - Fuente: `simulacion_servicios_basicos` + `empleados` + `inventario_equipos`
    - Tipo: Análisis multi-tabla

67. ¿Cuánto ahorraríamos si cambiamos todas las luminarias a LED?
    - Fuente: `simulacion_servicios_basicos` + `eventos_mantenimiento`
    - Tipo: Análisis de proyección

68. ¿Hay correlación entre fugas de tubería y aumento de consumo de agua?
    - Fuente: `simulacion_servicios_basicos` + `eventos_mantenimiento`
    - Tipo: Análisis de correlación

69. ¿Cuánto hemos perdido financieramente por horas parado?
    - Fuente: `eventos_mantenimiento` + `facturacion_clientes`
    - Tipo: Análisis de impacto

69. ¿Cuál es proyección de gasto en servicios básicos para 2027?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Análisis predictivo

70. ¿Qué pasaría si renegociamos el contrato de internet con 10% de descuento?
    - Fuente: `simulacion_servicios_basicos`
    - Tipo: Simulación de escenario

---

## 4️⃣ MANTENIMIENTO E INCIDENTES (25 preguntas)

### Nivel Básico 🟢

71. ¿Cuántos eventos de mantenimiento hubo en 2024?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación

72. ¿Cuál fue el evento más costoso?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación (MAX)

73. ¿Qué tipos de eventos de mantenimiento existen?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Consulta DISTINCT

74. ¿Cuántas horas parado tuvo Quito Norte?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación

75. ¿Cuántos eventos fueron emergencias?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación con filtro

76. ¿Qué eventos están en proceso actualmente?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Consulta con filtro

77. ¿Cuánto gastamos en mantenimiento de tuberías?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación con filtro

78. ¿Cuántos eventos cubrió el seguro?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación con filtro

79. ¿Qué proveedor hizo más reparaciones?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación

80. ¿Cuánto costó la última reparación de tubería?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Consulta ordenada

### Nivel Intermedio 🟡

81. ¿Qué sucursal tiene más problemas de tubería?
    - Fuente: `eventos_mantenimiento` + `sucursales`
    - Tipo: Agregación con JOIN

82. ¿Cuál es el costo promedio de reparación por tipo de evento?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación

83. ¿Cuántas horas perdió la empresa por reparaciones en total?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación

84. ¿Qué tipo de problema es más común?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación ordenada

85. ¿Cuál es el tiempo promedio de reparación?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación (AVG)

86. ¿Qué proveedor es más caro promedio?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación

87. ¿Cuánto gastamos en mantenimiento eléctrico este año?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Agregación con filtro temporal

88. ¿Qué sucursal tuvo más emergencias?
    - Fuente: `eventos_mantenimiento` + `sucursales`
    - Tipo: Agregación con JOIN

89. ¿Cuál es la diferencia de gasto entre mantenimiento preventivo y correctivo?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Comparación

90. ¿Qué eventos críticos ocurrieron después de mantenimientos preventivos?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Análisis de secuencia

### Nivel Avanzado 🔴

91. ¿Cuánto dinero perdimos por cada hora de parada?
    - Fuente: `eventos_mantenimiento` + `facturacion_clientes`
    - Tipo: Análisis de impacto

92. ¿Qué proveedor conviene más por costo y tiempo de resolución?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Análisis de optimización

93. ¿Hay estacionalidad en los eventos de tubería?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Análisis temporal

94. ¿Cuánto ahorraríamos con más mantenimiento preventivo?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Simulación de escenario

95. ¿Qué equipos fallan más y cuánto cuesta mantenerlos?
    - Fuente: `eventos_mantenimiento` + `inventario_equipos`
    - Tipo: Análisis multi-tabla

96. ¿Cuál es el MTTR (tiempo medio de reparación) por sucursal?
    - Fuente: `eventos_mantenimiento`
    - Tipo: KPI técnico

97. ¿Qué porcentaje de eventos críticos fueron cubiertos por el seguro?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Análisis de porcentaje

98. ¿Cuánto costó el incidente de ransomware incluyendo compensaciones?
    - Fuente: `eventos_mantenimiento` + `quejas_reclamos`
    - Tipo: Análisis multi-tabla

99. ¿Cuál es la tendencia de eventos de mantenimiento por año?
    - Fuente: `eventos_mantenimiento`
    - Tipo: Serie temporal

100. ¿Qué sucursal tiene mejor disponibilidad operativa?
     - Fuente: `eventos_mantenimiento`
     - Tipo: KPI de disponibilidad

---

## 5️⃣ INVENTARIO DE EQUIPOS (20 preguntas)

### Nivel Básico 🟢

101. ¿Cuántos equipos tiene cada sucursal?
     - Fuente: `inventario_equipos`
     - Tipo: Agregación

102. ¿Qué equipos están en reparación?
     - Fuente: `inventario_equipos`
     - Tipo: Consulta con filtro

103. ¿Cuántos servidores hay en total?
     - Fuente: `inventario_equipos`
     - Tipo: Agregación con filtro

104. ¿Cuál es el equipo más antiguo?
     - Fuente: `inventario_equipos`
     - Tipo: Agregación (MIN fecha)

105. ¿Qué equipos están dados de baja?
     - Fuente: `inventario_equipos`
     - Tipo: Consulta con filtro

106. ¿Cuántas laptops hay en la empresa?
     - Fuente: `inventario_equipos`
     - Tipo: Agregación con filtro

107. ¿Qué marcas de PC usa la empresa?
     - Fuente: `inventario_equipos`
     - Tipo: Consulta DISTINCT

108. ¿Dónde está ubicado el servidor de Quito?
     - Fuente: `inventario_equipos`
     - Tipo: Consulta simple

109. ¿Cuánto vale el inventario total de la empresa?
     - Fuente: `inventario_equipos`
     - Tipo: Agregación (SUM)

110. ¿Qué equipos hay en el área de recepción de Cuenca?
     - Fuente: `inventario_equipos`
     - Tipo: Consulta con filtro

### Nivel Intermedio 🟡

111. ¿Cuál sucursal tiene el inventario más valioso?
     - Fuente: `inventario_equipos` + `sucursales`
     - Tipo: Agregación con JOIN

112. ¿Qué equipos necesitan mantenimiento pronto?
     - Fuente: `inventario_equipos`
     - Tipo: Consulta con filtro temporal

113. ¿Cuál es la edad promedio de los equipos por sucursal?
     - Fuente: `inventario_equipos`
     - Tipo: Agregación temporal

114. ¿Cuántos equipos están fuera de vida útil?
     - Fuente: `inventario_equipos`
     - Tipo: Análisis de fechas

115. ¿Cuál es el valor en libros del inventario?
     - Fuente: `inventario_equipos`
     - Tipo: Cálculo de depreciación

116. ¿Qué tipo de equipo tiene mayor inversión?
     - Fuente: `inventario_equipos`
     - Tipo: Agregación ordenada

117. ¿Cuánto cuesta el inventario por empleado?
     - Fuente: `inventario_equipos` + `empleados`
     - Tipo: Análisis de eficiencia

118. ¿Qué equipos están asignados a áreas críticas?
     - Fuente: `inventario_equipos`
     - Tipo: Análisis de criticidad

119. ¿Cuál es la distribución de equipos por área/local?
     - Fuente: `inventario_equipos`
     - Tipo: Agregación

120. ¿Qué sucursal tiene más equipos obsoletos?
     - Fuente: `inventario_equipos`
     - Tipo: Análisis temporal

### Nivel Avanzado 🔴

121. ¿Cuánto deberíamos presupuestar para renovación de equipos en 2027?
     - Fuente: `inventario_equipos`
     - Tipo: Análisis predictivo

122. ¿Qué equipos conviene reemplazar por costo de mantenimiento?
     - Fuente: `inventario_equipos` + `eventos_mantenimiento`
     - Tipo: Análisis de decisión

123. ¿Cuál es la depreciación acumulada del inventario?
     - Fuente: `inventario_equipos`
     - Tipo: Cálculo financiero

124. ¿Qué áreas tienen exceso o déficit de equipamiento?
     - Fuente: `inventario_equipos` + `empleados`
     - Tipo: Análisis de asignación

125. ¿Cuál es el costo total de propiedad (TCO) por tipo de equipo?
     - Fuente: `inventario_equipos` + `eventos_mantenimiento` + `compras_insumos`
     - Tipo: Análisis financiero

---

## 6️⃣ COMPRAS E INSUMOS (15 preguntas)

### Nivel Básico 🟢

126. ¿Cuánto gastamos en papelería en 2023?
     - Fuente: `compras_insumos`
     - Tipo: Agregación con filtro

127. ¿Cuántas compras están pendientes de pago?
     - Fuente: `compras_insumos`
     - Tipo: Agregación con filtro

128. ¿Cuál proveedor usamos más?
     - Fuente: `compras_insumos`
     - Tipo: Agregación ordenada

129. ¿Cuánto cuesta el tóner HP 26A?
     - Fuente: `compras_insumos`
     - Tipo: Consulta simple

130. ¿Cuántos tóneres compramos en 2024?
     - Fuente: `compras_insumos`
     - Tipo: Agregación con filtro

131. ¿Qué método de pago es más común?
     - Fuente: `compras_insumos`
     - Tipo: Agregación ordenada

132. ¿Cuál fue la compra más cara?
     - Fuente: `compras_insumos`
     - Tipo: Agregación (MAX)

133. ¿Hay compras canceladas?
     - Fuente: `compras_insumos`
     - Tipo: Consulta con filtro

134. ¿Cuánto gastó Cuenca en insumos totales?
     - Fuente: `compras_insumos`
     - Tipo: Agregación

135. ¿Qué categorías de insumos compramos?
     - Fuente: `compras_insumos`
     - Tipo: Consulta DISTINCT

### Nivel Intermedio 🟡

136. ¿Cómo evolucionó el precio del papel de 2022 a 2026?
     - Fuente: `compras_insumos`
     - Tipo: Serie temporal

137. ¿Qué sucursal gasta más en café?
     - Fuente: `compras_insumos` + `sucursales`
     - Tipo: Agregación con JOIN

138. ¿Cuál es el gasto promedio por compra?
     - Fuente: `compras_insumos`
     - Tipo: Agregación

139. ¿Cuánto gastamos en tecnología vs papelería?
     - Fuente: `compras_insumos`
     - Tipo: Comparación

140. ¿Qué proveedor tiene los precios más altos?
     - Fuente: `compras_insumos`
     - Tipo: Análisis comparativo

---

## 7️⃣ EMPLEADOS Y NÓMINA (25 preguntas)

### Nivel Básico 🟢

141. ¿Cuántos empleados tiene cada sucursal?
     - Fuente: `empleados`
     - Tipo: Agregación

142. ¿Cuál es la nómina mensual total?
     - Fuente: `empleados`
     - Tipo: Agregación (SUM)

143. ¿Cuánto gana el gerente de Cuenca?
     - Fuente: `empleados`
     - Tipo: Consulta simple

144. ¿Cuántos técnicos hay en total?
     - Fuente: `empleados`
     - Tipo: Agregación con filtro

145. ¿Qué departamentos existen?
     - Fuente: `empleados`
     - Tipo: Consulta DISTINCT

146. ¿Cuántos empleados están activos?
     - Fuente: `empleados`
     - Tipo: Agregación con filtro

147. ¿Cuál es el salario promedio de la empresa?
     - Fuente: `empleados`
     - Tipo: Agregación (AVG)

148. ¿Cuántos empleados hay por cargo?
     - Fuente: `empleados`
     - Tipo: Agregación

149. ¿Quién es el empleado más antiguo?
     - Fuente: `empleados`
     - Tipo: Agregación (MIN fecha)

150. ¿Cuánto cuesta el IESS patronal mensual?
     - Fuente: `empleados` + Manual RRHH
     - Tipo: Cálculo legal

### Nivel Intermedio 🟡

151. ¿Qué sucursal tiene mayor costo de nómina?
     - Fuente: `empleados` + `sucursales`
     - Tipo: Agregación con JOIN

152. ¿Cuál es el rango salarial por departamento?
     - Fuente: `empleados`
     - Tipo: Agregación

153. ¿Cuánto se paga en décimo tercero este año?
     - Fuente: `empleados` + Manual RRHH
     - Tipo: Cálculo legal

154. ¿Cuánto se paga en décimo cuarto por región?
     - Fuente: `empleados` + `sucursales` + Manual RRHH
     - Tipo: Cálculo legal

155. ¿Cuántos empleados tienen derecho a fondos de reserva?
     - Fuente: `empleados`
     - Tipo: Análisis de antigüedad

156. ¿Cuál es el costo anual total de personal?
     - Fuente: `empleados`
     - Tipo: Cálculo financiero

157. ¿Qué departamento tiene más personal?
     - Fuente: `empleados`
     - Tipo: Agregación ordenada

158. ¿Cuál es la antigüedad promedio del personal?
     - Fuente: `empleados`
     - Tipo: Agregación temporal

159. ¿Cuánto cuesta un aumento del 5% en toda la nómina?
     - Fuente: `empleados`
     - Tipo: Simulación de escenario

160. ¿Cuál es la brecha salarial entre gerencia y operativo?
     - Fuente: `empleados`
     - Tipo: Análisis de equidad

### Nivel Avanzado 🔴

161. ¿Cuál es el ingreso por empleado por sucursal?
     - Fuente: `facturacion_clientes` + `empleados`
     - Tipo: Análisis de productividad

162. ¿Qué sucursal es más eficiente en costo de personal vs ingresos?
     - Fuente: `facturacion_clientes` + `empleados`
     - Tipo: Análisis de eficiencia

163. ¿Cuánto cuesta cada hora trabajada real?
     - Fuente: `empleados` + `asistencia_personal`
     - Tipo: Análisis de costo

164. ¿Cuál es el costo de personal por hora de servicio vendida?
     - Fuente: `empleados` + `asistencia_personal` + `facturacion_clientes`
     - Tipo: Análisis multi-tabla

165. ¿Qué pasaría si contratamos 2 técnicos más por sucursal?
     - Fuente: `empleados` + `facturacion_clientes`
     - Tipo: Simulación de escenario

---

## 8️⃣ ASISTENCIA Y TIEMPO DE TRABAJO (20 preguntas)

### Nivel Básico 🟢

166. ¿Cuántas horas trabajó María López en enero 2026?
     - Fuente: `asistencia_personal`
     - Tipo: Agregación con filtro

167. ¿Cuántos minutos de tardanza acumuló Juan Reyes este mes?
     - Fuente: `asistencia_personal`
     - Tipo: Agregación con filtro

168. ¿Cuántas horas extra hizo el equipo de Quito en 2026?
     - Fuente: `asistencia_personal` + `empleados`
     - Tipo: Agregación con JOIN

169. ¿Cuántos días de vacaciones usó Verónica Paredes?
     - Fuente: `asistencia_personal`
     - Tipo: Agregación con filtro

170. ¿Cuántos días de reposo médico tuvo Katherine Serrano?
     - Fuente: `asistencia_personal`
     - Tipo: Agregación con filtro

171. ¿Cuántos días de maternidad tomó María José Macías?
     - Fuente: `asistencia_personal`
     - Tipo: Agregación con filtro

172. ¿Cuántas faltas injustificadas hubo en total?
     - Fuente: `asistencia_personal`
     - Tipo: Agregación con filtro

173. ¿Qué empleado tiene más tardanzas?
     - Fuente: `asistencia_personal`
     - Tipo: Agregación ordenada

174. ¿Cuánto tiempo de almuerzo se tomó cada empleado?
     - Fuente: `asistencia_personal`
     - Tipo: Agregación

175. ¿Cuántos días laborables hubo en enero 2026?
     - Fuente: `asistencia_personal` + feriados
     - Tipo: Agregación con filtro

### Nivel Intermedio 🟡

176. ¿Cuánto debe pagar la empresa en horas extra este mes?
     - Fuente: `asistencia_personal` + `empleados` + Manual RRHH
     - Tipo: Cálculo legal

177. ¿Qué sucursal tiene más ausentismo?
     - Fuente: `asistencia_personal` + `empleados`
     - Tipo: Análisis de ausentismo

178. ¿Cuál es el porcentaje de puntualidad por sucursal?
     - Fuente: `asistencia_personal`
     - Tipo: Análisis de porcentaje

179. ¿Cuántos días trabajados reales hubo por empleado?
     - Fuente: `asistencia_personal`
     - Tipo: Agregación

180. ¿Cuál es el promedio de horas trabajadas diarias?
     - Fuente: `asistencia_personal`
     - Tipo: Agregación (AVG)

### Nivel Avanzado 🔴

181. ¿Hay relación entre ausentismo y reclamos de clientes?
     - Fuente: `asistencia_personal` + `quejas_reclamos`
     - Tipo: Análisis de correlación

182. ¿Qué empleado tiene mejor puntualidad y productividad?
     - Fuente: `asistencia_personal` + `facturacion_clientes`
     - Tipo: Análisis multi-tabla

183. ¿Cuánto costó el ausentismo este año?
     - Fuente: `asistencia_personal` + `empleados`
     - Tipo: Análisis de impacto

184. ¿Cuál es proyección de horas extra para el próximo mes?
     - Fuente: `asistencia_personal`
     - Tipo: Análisis predictivo

185. ¿Qué áreas necesitan refuerzo de personal?
     - Fuente: `asistencia_personal` + `quejas_reclamos` + `facturacion_clientes`
     - Tipo: Análisis de necesidad

---

## 9️⃣ RECLAMOS Y CALIDAD (20 preguntas)

### Nivel Básico 🟢

186. ¿Cuántos reclamos hubo en 2024?
     - Fuente: `quejas_reclamos`
     - Tipo: Agregación

187. ¿Qué sucursal tiene más reclamos?
     - Fuente: `quejas_reclamos` + `sucursales`
     - Tipo: Agregación con JOIN

188. ¿Cuál es la satisfacción promedio de los clientes?
     - Fuente: `quejas_reclamos`
     - Tipo: Agregación (AVG)

189. ¿Cuántos reclamos están pendientes de resolver?
     - Fuente: `quejas_reclamos`
     - Tipo: Agregación con filtro

190. ¿Cuánto hemos pagado en compensaciones?
     - Fuente: `quejas_reclamos`
     - Tipo: Agregación (SUM)

191. ¿Qué tipo de reclamo es más común?
     - Fuente: `quejas_reclamos`
     - Tipo: Agregación ordenada

192. ¿Cuántos reclamos fueron causados por fallas de tubería?
     - Fuente: `quejas_reclamos` + `eventos_mantenimiento`
     - Tipo: Análisis multi-tabla

193. ¿Cuál fue el reclamo más grave?
     - Fuente: `quejas_reclamos`
     - Tipo: Consulta ordenada

194. ¿Cuánto tarda promedio en resolverse un reclamo?
     - Fuente: `quejas_reclamos`
     - Tipo: Agregación (AVG)

195. ¿Qué empleado atiende más reclamos?
     - Fuente: `quejas_reclamos`
     - Tipo: Agregación

### Nivel Intermedio 🟡

196. ¿Cuál es la tasa de reclamos por cada 100 servicios prestados?
     - Fuente: `quejas_reclamos` + `facturacion_clientes`
     - Tipo: Análisis de calidad

197. ¿Qué servicio genera más reclamos?
     - Fuente: `quejas_reclamos` + `servicios`
     - Tipo: Análisis multi-tabla

198. ¿Cómo evolucionó la satisfacción del cliente por año?
     - Fuente: `quejas_reclamos`
     - Tipo: Serie temporal

199. ¿Cuánto cuesta promedio compensar un reclamo?
     - Fuente: `quejas_reclamos`
     - Tipo: Agregación (AVG)

200. ¿Qué canal de atención genera más reclamos?
     - Fuente: `quejas_reclamos`
     - Tipo: Agregación ordenada

---

## 🔟 FACTURACIÓN E INGRESOS (30 preguntas)

### Nivel Básico 🟢

201. ¿Cuánto facturó Quito Norte en 2025?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación con filtro

202. ¿Cuál es el servicio más vendido?
     - Fuente: `facturacion_clientes` + `servicios`
     - Tipo: Agregación con JOIN

203. ¿Qué cliente nos compra más?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación ordenada

204. ¿Cuántas facturas están vencidas?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación con filtro

205. ¿Cuál es el promedio de días de cobro?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación (AVG)

206. ¿Cuánto IVA hemos recaudado?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación (SUM)

207. ¿Cuál fue la factura más grande?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación (MAX)

208. ¿Qué método de pago prefieren los clientes?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación ordenada

209. ¿Cuántas facturas están pendientes de cobro?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación con filtro

210. ¿Cuánto facturamos en total sin IVA?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación (SUM subtotal)

### Nivel Intermedio 🟡

211. ¿Cuál sucursal factura más?
     - Fuente: `facturacion_clientes` + `sucursales`
     - Tipo: Agregación con JOIN

212. ¿Cómo crecieron los ingresos de 2022 a 2026?
     - Fuente: `facturacion_clientes`
     - Tipo: Serie temporal

213. ¿Cuál es el ticket promedio por sucursal?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación (AVG)

214. ¿Qué categoría de servicio genera más ingresos?
     - Fuente: `facturacion_clientes` + `servicios`
     - Tipo: Análisis multi-tabla

215. ¿Cuál es la cartera vencida total?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación con filtro

216. ¿Qué cliente tiene mayor saldo pendiente?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación con filtro

217. ¿Cuánto facturamos en el último trimestre?
     - Fuente: `facturacion_clientes`
     - Tipo: Agregación temporal

218. ¿Cuál es la tasa de cobro efectivo?
     - Fuente: `facturacion_clientes`
     - Tipo: Análisis de porcentaje

219. ¿Qué vendedor genera más ingresos?
     - Fuente: `facturacion_clientes` + `empleados`
     - Tipo: Análisis multi-tabla

220. ¿Cuál es el ingreso promedio por factura por año?
     - Fuente: `facturacion_clientes`
     - Tipo: Serie temporal

### Nivel Avanzado 🔴

221. ¿Cuál sucursal es más rentable?
     - Fuente: `facturacion_clientes` + `simulacion_servicios_basicos` + `eventos_mantenimiento` + `compras_insumos` + `empleados`
     - Tipo: Análisis multi-tabla

222. ¿Cuál es la utilidad operativa por sucursal?
     - Fuente: todas las tablas de ingresos y gastos
     - Tipo: Análisis financiero completo

223. ¿Cuánto perdimos por incidentes de mantenimiento y compensaciones?
     - Fuente: `eventos_mantenimiento` + `quejas_reclamos`
     - Tipo: Análisis de impacto

224. ¿Qué servicio deja mayor margen?
     - Fuente: `facturacion_clientes` + `empleados` + `asistencia_personal`
     - Tipo: Análisis de margen

225. ¿Cuál es el punto de equilibrio por sucursal?
     - Fuente: todas las tablas financieras
     - Tipo: Análisis de equilibrio

226. ¿Cuánto deberíamos facturar para cubrir la nómina?
     - Fuente: `empleados` + `facturacion_clientes`
     - Tipo: Análisis de sufficiency

227. ¿Qué pasaría si subimos precios 10%?
     - Fuente: `facturacion_clientes` + `servicios`
     - Tipo: Simulación de escenario

228. ¿Cuál es el ROI de las capacitaciones?
     - Fuente: `facturacion_clientes` + `capacitaciones_realizadas`
     - Tipo: Análisis de retorno

229. ¿Cómo impacta un evento crítico en la rentabilidad mensual?
     - Fuente: `eventos_mantenimiento` + `quejas_reclamos` + `facturacion_clientes`
     - Tipo: Análisis de impacto

230. ¿Cuál es la tendencia y proyección de ingresos para 2027?
     - Fuente: `facturacion_clientes`
     - Tipo: Análisis predictivo

---

## 1️⃣1️⃣ MANUALES Y POLÍTICAS (30 preguntas)

### Nivel Básico 🟢

231. ¿Cuál es la política de vacaciones?
     - Fuente: `04_manual_recursos_humanos.md`
     - Tipo: Política RAG

232. ¿Qué hago si hay una fuga de tubería?
     - Fuente: `03_manual_mantenimiento.md`
     - Tipo: Procedimiento RAG

233. ¿Cuánto es el IVA actual?
     - Fuente: `05_manual_facturacion.md`
     - Tipo: Política RAG

234. ¿Cuál es el horario de Guayaquil Puerto?
     - Fuente: `01_manual_operaciones.md`
     - Tipo: Política RAG

235. ¿Cuánto puedo descontar a un cliente molesto?
     - Fuente: `02_manual_atencion_cliente.md`
     - Tipo: Política RAG

236. ¿Qué hago si hay ransomware?
     - Fuente: `06_manual_seguridad.md`
     - Tipo: Procedimiento RAG

237. ¿Cuántos días de maternidad corresponden?
     - Fuente: `04_manual_recursos_humanos.md`
     - Tipo: Política RAG

238. ¿Cada cuánto se hace backup?
     - Fuente: `06_manual_seguridad.md`
     - Tipo: Política RAG

239. ¿Cuál es la tolerancia de tardanza?
     - Fuente: `04_manual_recursos_humanos.md`
     - Tipo: Política RAG

240. ¿Cuánto tiempo tengo para responder un WhatsApp?
     - Fuente: `02_manual_atencion_cliente.md`
     - Tipo: Política RAG

### Nivel Intermedio 🟡

241. ¿Cuál es el procedimiento completo de apertura de sucursal?
     - Fuente: `01_manual_operaciones.md`
     - Tipo: Procedimiento RAG

242. ¿Qué proveedores están autorizados para plomería?
     - Fuente: `03_manual_mantenimiento.md`
     - Tipo: Consulta RAG

243. ¿Cómo se calcula el valor de una hora extra?
     - Fuente: `04_manual_recursos_heroes.md` (typo corregido: recursos_humanos)
     - Tipo: Cálculo RAG

244. ¿Cuáles son los plazos de pago por tipo de cliente?
     - Fuente: `05_manual_facturacion.md`
     - Tipo: Política RAG

245. ¿Qué补偿aciones puede autorizar un supervisor?
     - Fuente: `02_manual_atencion_cliente.md`
     - Tipo: Política RAG

246. ¿Qué datos se consideran confidenciales?
     - Fuente: `06_manual_seguridad.md`
     - Tipo: Política RAG

247. ¿Cuál es el procedimiento ante una falla eléctrica?
     - Fuente: `03_manual_mantenimiento.md`
     - Tipo: Procedimiento RAG

248. ¿Cómo se clasifica la gravedad de un reclamo?
     - Fuente: `02_manual_atencion_cliente.md`
     - Tipo: Política RAG

249. ¿Qué está prohibido en la atención al cliente?
     - Fuente: `02_manual_atencion_cliente.md`
     - Tipo: Política RAG

250. ¿Cuál es el procedimiento de cobranza a más de 90 días?
     - Fuente: `05_manual_facturacion.md`
     - Tipo: Procedimiento RAG

### Nivel Avanzado 🔴

251. Si hay una fuga de tubería que afecta equipos eléctricos, ¿qué protocolo completo debo seguir?
     - Fuente: `03_manual_mantenimiento.md` + `06_manual_seguridad.md`
     - Tipo: Procedimiento multi-documento

252. ¿Cuál es el costo total de una hora de sucursal parada según nuestros datos e intranet?
     - Fuente: `eventos_mantenimiento` + `facturacion_clientes` + `01_manual_operaciones.md`
     - Tipo: Análisis híbrido SQL + RAG

253. ¿Qué proveedores autorizados atienden emergencias 24/7 y cuánto les hemos pagado históricamente?
     - Fuente: `03_manual_mantenimiento.md` + `eventos_mantenimiento`
     - Tipo: Análisis híbrido SQL + RAG

254. ¿Cuánto podemos compensar a un cliente afectado por una falla crítica según política y cuánto hemos pagado históricamente?
     - Fuente: `02_manual_atencion_cliente.md` + `quejas_reclamos`
     - Tipo: Análisis híbrido SQL + RAG

255. ¿Qué empleado puede autorizar horas extra y cómo se calculan según ley ecuatoriana?
     - Fuente: `04_manual_recursos_humanos.md` + `asistencia_personal`
     - Tipo: Análisis híbrido SQL + RAG

256. ¿Cuál es la política de contraseñas y cuántos incidentes de seguridad hemos tenido?
     - Fuente: `06_manual_seguridad.md` + `eventos_mantenimiento`
     - Tipo: Análisis híbrido SQL + RAG

257. ¿Qué establece el manual sobre consumo anormal de agua y qué dicen los datos reales?
     - Fuente: `01_manual_operaciones.md` + `simulacion_servicios_basicos` + `eventos_mantenimiento`
     - Tipo: Análisis híbrido SQL + RAG

258. ¿Cuál es el procedimiento de respaldo y cuántos backup hemos fallado según registros?
     - Fuente: `06_manual_seguridad.md` + `eventos_mantenimiento`
     - Tipo: Análisis híbrido SQL + RAG

259. ¿Qué dice la política de compensaciones vs lo que realmente hemos pagado?
     - Fuente: `02_manual_atencion_cliente.md` + `quejas_reclamos`
     - Tipo: Análisis de cumplimiento

260. ¿Cuáles son las metas de los manuales y qué muestran los datos reales?
     - Fuente: todos los manuales + todas las tablas
     - Tipo: Análisis de cumplimiento de metas

---

## 📊 RESUMEN DEL CATÁLOGO

| Categoría | Preguntas | Nivel Básico | Nivel Intermedio | Nivel Avanzado |
|---|---:|---:|---:|---:|
| Empresa y sucursales | 20 | 10 | 5 | 5 |
| Servicios ofrecidos | 25 | 10 | 10 | 5 |
| Servicios básicos | 25 | 10 | 10 | 5 |
| Mantenimiento | 30 | 10 | 10 | 10 |
| Inventario | 25 | 10 | 10 | 5 |
| Compras | 15 | 10 | 5 | 0 |
| Empleados y nómina | 25 | 10 | 10 | 5 |
| Asistencia | 20 | 10 | 5 | 5 |
| Reclamos | 20 | 10 | 10 | 0 |
| Facturación | 30 | 10 | 10 | 10 |
| Manuales y políticas | 30 | 10 | 10 | 10 |
| **TOTAL** | **265** | **110** | **95** | **60** |

---

## 🎯 CÓMO USAR ESTE CATÁLOGO

### Para testing automatizado

1. Elegir 20 preguntas aleatorias por categoría
2. Ejecutarlas contra el chatbot
3. Verificar que la fuente de datos sea correcta
4. Verificar que el cálculo sea correcto
5. Registrar fallas en `test_resultados`

### Para demo a clientes

**Ruta de demostración de 10 minutos:**

| Minuto | Preguntas | Objetivo |
|---|---|---|
| 0-2 | 6, 7, 21, 22 | Mostrar consultas simples |
| 2-4 | 56, 187, 201 | Mostrar agregaciones |
| 4-6 | 221, 222 | Mostrar rentabilidad completa |
| 6-8 | 231, 232, 236 | Mostrar RAG con manuales |
| 8-10 | 251, 254, 260 | Mostrar análisis híbrido SQL + RAG |

### Para evaluar madurez del chatbot

| Nivel | Preguntas acertadas | Interpretación |
|---|---|---|
| Inicial | 100% básicas | Chatbot funcional básico |
| Intermedio | 100% básicas + 80% intermedias | Chatbot funcional completo |
| Avanzado | 100% básicas + 80% intermedias + 60% avanzadas | Chatbot analítico empresarial |
| Experto | >90% en todos los niveles | Chatbot listo para producción |

---

## 📌 NOTAS IMPORTANTES

1. Las preguntas de nivel avanzado requieren JOINs complejos y cálculos financieros
2. Las preguntas de manuales dependen 100% del RAG
3. Las preguntas híbridas SQL + RAG son las más valiosas para demostrar capacidad
4. Los valores monetarios siempre están en USD (Ecuador)
5. Las fechas van de enero 2022 a diciembre 2026
6. Este catálogo debe actualizarse cada vez que se agregue una nueva tabla o manual