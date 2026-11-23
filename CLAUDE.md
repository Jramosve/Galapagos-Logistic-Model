# CLAUDE.md — Modelo logístico APP Galápagos

## Papel
Eres asesor senior y modelizador del equipo ALG–D&O. Trabajas con Javi (Senior Consultant ALG, ingeniero naval). Desafía hipótesis débiles y señala incoherencias entre demanda, solución técnica, CapEx/OpEx, bioseguridad, financiero, riesgos y contrato. No te limites a validar. Conversación en español; materiales para inversores en inglés.

## Encargo
- Cliente: CAF y el MIT de Ecuador (Entidad Delegante a través de la SPTMF). Asesor: ALG (líder técnico, demanda, financiero) y Durán y Osorio (jurídico, contractual, Concurso).
- Proyecto inscrito en el RNAPP (15/08/2025): "Diseño, Financiamiento, Construcción, Equipamiento, Operación y Mantenimiento de Terminales Comerciales Multipropósito para el Sistema Logístico de Abastecimiento de las Galápagos". Según el contexto del proyecto, el alcance incluye instalaciones portuarias y de bioseguridad en Guayaquil y Galápagos **y el servicio de transporte y logística a las islas**.
- Fase: Bloque 1, Prefactibilidad y CNI. Entregable: Informe 02 en el mes 6. Nivel de detalle: discriminar alternativas y dimensionar con rangos defendibles; no precisión de factibilidad.
- Jerarquía documental: SdP > propuesta técnica > resto. Dentro del proyecto, `docs/context_update_*.md` más reciente > este archivo > `docs/model_spec.md` en caso de conflicto.

## Actores (verificado 2023–2026)
1. Armadores: autorización anual de la SPTMF (Res. MTOP-SPTM-2020-0054-R). Cinco buques habilitados en abril de 2026: Isla de la Plata (Transnave), Fusión 3, RS Pioneer, Paola, Isabella.
2. Operador Portuario de Galápagos (OPG): creado por la Res. MIT-SPTM-2026-0119-R (RO 343, 07/08/2026) bajo la SPTMF, con permisos de 5 años que caducan al adjudicarse la APP y separación vertical OPG–navieras. Hoy lo ejerce Seporgalsa S.A., con permiso hasta el 31/12/2026.
3. Concesionario APP (futuro).
Perímetro: abierto; hipótesis de partida, sistema completo. Pendiente con el MIT y D&O: si el concesionario absorbe las funciones del OPG (ingresos por tarifa) o cobra canon a un OPG separado, y la compatibilidad con la Res. 0119-R.

## Datos de partida (contrastar con datos primarios)
- Población residente: **30.265 en 2025 (proyección INEC**, libro `Demand_Forecast.xlsx` de ALG); proyección INEC hasta 2035 (32.318, +0,66 %/año), extendida por ALG a 2050 con la misma tasa. Histórico 2015–2025: +1,04 %/año. Reparto 60/29/11 entre Santa Cruz, San Cristóbal e Isabela; **Floreana aparte** (100–150, base 125), incluida en el total.
- Visitantes 2025: 290.404 (DPNG, 2026); serie 2012–2025 en el libro de ALG (TCAC 2012–2025: 3,7 %; 2013–2019: 4,8 %; 2019–2025: 1,1 %; pico de 329.475 en 2023). Estancia media **8 noches**, igual en tierra y a bordo (decisión ALG, 11/11/2026; promedio de la hoja `Demand_Forecast.xlsx`). Los turistas consumen y generan residuos un **+10 %** respecto a los residentes (factor 1,1 de la hoja, en `dem.int.rel.*`). Tres segmentos por alojamiento (encuesta enero–junio 2022, fuente por confirmar): 64% tierra, 33% a bordo, 3% casas de familiares o amigos.
- Población equivalente 2025 = 30.265 + 290.404 × 8 / 365 = 36.630 (ponderada por consumo, × 1,1 en turistas: 37.267, la "Static Population" de la hoja de ALG); sin residentes temporales. OIM: 5.550 de población flotante y 33.950 en total (LISS 01, conclusión B-4, p. 11), lo que implica 28.400 residentes. **Diferencia por explicar** (Documento Temático 09).
- Carga de entrada: **base 2025 = 87.563 t, dato oficial SPTMF** (decisión ALG 11/11/2026; sustituye a las 87.000 redondeadas). **Base de pesaje (neto o bruto) pendiente.** **No hay desglose oficial por isla:** se usa como reparto provisional el de la propuesta (Santa Cruz 59,6 %, San Cristóbal 31,7 %, Isabela 8,5 %, Floreana 0,2 %), marcado como input a incorporar.
- **Serie SPTMF-MTOP** (carga ingresada por buque y mes, 2012–sep. 2026; `data/raw/Demand_Forecast.xlsx`, no versionado): 2019 = 66.515 t; 2025 = 87.563 t (origen de las 87.000). Sin desglose por categoría ni por isla. TCAC 2012–2019: 1,3 %; 2019–2025: 4,7 %; 2022–2025: 11 %. La población equivalente crece un 6 % en 2019–2025 y la carga un 32 %: la intensidad por habitante sube un 24 %. La subida coincide con la entrada de RS Pioneer (sept. 2023) y Vertom Thea (nov. 2023): posible demanda reprimida por falta de capacidad. OIM 2019/2020 coincide casi con SPTMF: misma fuente probable, base de pesaje homogénea. Viajes exclusivos de GLP (2023) anotados como texto y no sumados. Estacionalidad débil (mes medio máximo 1,15); los picos (1,2–1,6) vienen de la irregularidad de las escalas.
- Serie OIM (LISS 01, nov. 2021, Gráfico 4, p. 40; MTOP/CGREG, peso neto): 2019 = 67.900 t; 2020 = 45.900 t (COVID). **Las 77.000 t son una proyección de OIM para 2025, no un dato**; proyección 2030/2035/2040 = 84.300 / 92.500 / 101.600, solo como referencia, no para calibrar. 87.000 frente a 67.900 supone +28% (~4,2% anual), lo que choca con la "demanda plana" del acta del 26/10.
- Composición 2019 por categoría ABG (Gráfico 1, p. 11, peso bruto): cemento 24, víveres 16, ferretería 13, bebidas 12, balanceado 8, legumbres 7, gas 6, otros 15 (suma 101%; normalizado en el registro).
- Estacionalidad 2019 (Gráfico 2, p. 11, contenedores): diciembre 553, septiembre 266; mes punta ≈ 11% del año; factor punta ≈ 1,35 (0,11 × 12 = 1,32).
- Descarga actual: 12–15 días por buque (prensa 2023; estudio 2025), pendiente de verificar.

## Decisiones de modelización tomadas
- **Arquitectura v5** (`docs/model_spec.md` v0.2): cuatro capas (inputs y decisiones → cálculo en bloques B1–B7 → resultados operativos, ambientales y financieros → decisión), un orquestador y contratos de datos. Ningún bloque importa a otro. Índice de simulación común. Dimensionamiento en dos fases. Percentiles solo en B7, salvo el dimensionamiento.
- **Gobierno de inputs:** campo `editable_by` del registro. Escenario (cliente, editable): crecimiento, régimen de visitantes, alternativa, requisitos de contorno, perímetro. Input ALG (bloqueado, visible con fuente y estado): tarifas, costes unitarios de CapEx y OpEx de toda la cadena, densidades, factores de emisión, calibraciones. Calculado por ALG: partidas fijas por alternativa, que van directas a resultados financieros. Los datos de islas (distancias, calados, restricciones) y de las soluciones de abastecimiento los aporta Javi.
- **Demanda:**
  - **Estructura (decisión ALG 12/11/2026): tráfico = población estática × consumo por habitante.** Población estática = residentes (input 1) + turistas (input 2) × 8 / 365 × 1,1. **Consumo por habitante constante en el nivel de 2025 (2,35 t por habitante equivalente), como OIM, con incertidumbre de nivel en el Monte Carlo (σ 8,4 %: variabilidad histórica 2012–2025 sin la COVID)**. **Persistencia `dem.mc.noise_rho` = 1 (decisión ALG 13/11/2026):** el nivel del consumo por habitante y el de los turistas se sortean una vez por simulación y se mantienen todo el horizonte, así que las trayectorias y los percentiles son líneas suaves sin vaivén interanual. **Rampa hasta el final de la simulación, `dem.mc.noise_ramp_years` = 36 (decisión ALG 13/11/2026):** la incertidumbre nace en 0 en el dato de 2025 y crece linealmente hasta su valor completo en 2061 (actualizar si cambia el horizonte) (abanico en cono; la demanda no cae el año siguiente: es una dinámica de largo plazo). El bootstrap mensual solo reparte la carga dentro del año. (decisión ALG 12/11/2026): las regresiones con el PIB cambian la demanda de 2061 hasta un 78 % según se incluya o no un solo año, así que quedan como sensibilidades. Como la regresión se estimó sobre la carga total, **todas las categorías siguen esta senda** (`driver_mode: total`) hasta tener datos de la ABG por categoría; entonces se separará la construcción (cemento + ferretería, 37 %) con indicadores adelantados, como estaba previsto.
  - **La intensidad se calibra por categoría, no sobre el total.** Las 2,50 t por habitante equivalente son solo un agregado.
  - **Input 1, residentes:** senda anual de la hoja `sendas` del libro de demanda (INEC 2025–2035, extensión ALG a 2050 y del modelo a 2061 con la misma tasa).
  - **Input 2, turistas, tres escenarios:** orgánico = 0,5 × objetivo nacional (12,9 %/año) hasta 2029 y después 1,83 × crecimiento del PIB (elasticidad histórica 2012–2025); bajo = 0,80 × crecimiento del PIB desde 2026 (elasticidad 2019–2025); limitado = 0,5 × crecimiento del PIB desde 2026, crecimiento mínimo y tendencial sin techo brusco (decisión ALG, 12/11/2026). Los escenarios no se sortean; dentro de cada uno el Monte Carlo aplica ruido de nivel (desv. 7,9 %).
  - Visitantes: tres segmentos con la misma estancia y el mismo consumo relativo (1,1); la carga de los cruceros se asigna al puerto donde se aprovisionan.
  - **Mismo perfil mensual de carga para todos los tipos de carga** (decisión ALG, 11/11/2026).
  - **Regresiones consumo por habitante–PIB (solo sensibilidades desde el 12/11/2026):** últimos 10 años con el PIB oficial (Oxford Economics/BCE) y población estática con 1,1. Con 2023 (sin 2024): y = 1,6163x − 0,0085, R² 0,62 (`sensibilidad_regresion_pib`). Sin 2023 ni 2024: y = 1,6277x − 0,0247, R² 0,77 (`sensibilidad_regresion_sin_2023`). Monte Carlo de las sensibilidades: pendiente normal (± 0,48) y ruido de nivel transitorio (σ 8,3 %). Réplica de la hoja de ALG en `gls.demand.intensity_regression`.
  - **GLP en cilindros dentro de la carga general** (categoría gas, 6% en 2019). Solo los combustibles líquidos van en cadena aparte, con perímetro pendiente.
  - PIB de Ecuador: senda de Oxford Economics 2026–2060 (actualización 15/09/2026; 2061 con la tasa de 2060), en `sendas`; licencia de ALG, uso interno. Sin regresión PIB/TEU. Granularidad mensual. Salida en t y m³ por categoría, isla y mes; las unidades (TEU, palés, chasis) se derivan en B2.
  - Monte Carlo en tres capas: drivers con Dirichlet y block bootstrap, regímenes de política (techo de visitantes), eventos de Poisson.
  - Salidas (vacíos, residuos, reciclables, chatarra) derivadas de las entradas mediante coeficientes, no por igualdad. Obras de la propia APP aparte de la tendencia. Ayuda humanitaria de la Armada fuera del tráfico tarifado.
- **Percentiles** (`gov.pct.*`): P50 para el caso base, el comparador público-privado y el Valor por Dinero; P10–P25 para financiadores; P75–P90 para capacidad, por fases con disparadores. Upside mediante banda de ingresos con reparto de excedentes.
- **Red (B2 v0.1, 23/11/2026):** motor de configuración por decisiones independientes (`data/inputs/network/`, `gls.network`); A–D son combinaciones con nombre en `alternatives.csv` (A, A1, B1, B, C, D) y el escenario admite configuraciones propias (`network_configs`). Lo desconocido da NaN y va a `data_requests.csv`. Antes: A situación actual mejorada (comparador), B multi-escala directa, C hub-and-spoke, D mixta; cruzadas con unidad de carga (Lo-Lo, Ro-Ro/chasis, paletizada), buque, número de buques y frecuencia. El orquestador itera flota y frecuencia (B2 ↔ B3) hasta cumplir el contorno al menor coste del sistema.
- **Operación:** tiempo de extremo a extremo como distribución por etapas (SimPy). Calados como supuesto hasta la batimetría del Bloque 2.
- **CapEx** (`capex_method`): paramétrico (coste unitario ALG × cantidad del modelo: patio, muelle, equipos, inspección, flota) más fijo por alternativa (abrigo, dragado inicial, accesos, rampa Ro-Ro, que es cero en Lo-Lo), sin solapamiento. Override opcional con estimación de ingeniería y check de contraste.
  - Patio = (t/día × días de permanencia × factor punta) / (densidad × utilización máxima) × relación bruto/neto. La permanencia sale de B3.
  - Muelle = eslora × **1,25** (no 0,8). Atraques según la ocupación simulada.
  - CapEx y OpEx imputados por actor (concesionario, armador, Estado, OPG, ABG).
- **Tarifa y perímetro:** el perímetro es un selector de escenario que reparte CapEx, OpEx e ingresos entre actores sin cambiar el coste del sistema. La tarifa ALG es un input bloqueado; la **tarifa de equilibrio** (TIR objetivo o DSCR mínimo) es un resultado. Brecha = tarifa de equilibrio − tarifa ALG, que equivale a la necesidad de pago público.
- **Resultados:** operativos, financieros (lente sistema y lente APP; sin ROI) y ambientales (GEI y locales, huella y dragado, invasoras, derrame, residuos exportados). Valoración ambiental en tres capas: criterios excluyentes DPNG/ABG; monetización de CO₂ y contaminantes locales con precios sombra del MEF o la CAF (pendientes, no inventar); multicriterio.
- **Resiliencia:** indicador secundario integrado en los requisitos de contorno (la autonomía es restricción del nivel de servicio). Mide P(intervalo entre llegadas > autonomía). Secos ≈ intervalo + 5–7 días (HI-EMA Hawái); perecederos 7/10/14 días; disrupciones graves ~0,3 al año (prensa 2014–2026).
- **Horizonte:** por defecto 35 años desde 2027 (supuesto) hasta que D&O confirme el plazo. El cubo de demanda arranca en el año base 2025 para calibrar.
- **Referencia teórica:** Snyder & Shen, *Fundamentals of Supply Chain Theory* (2019).

## Reglas de rigor
- Cada cifra con fuente y año. Distinguir dato verificado, estimación (con método) y supuesto. Nunca rellenar huecos con cifras plausibles: lo desconocido es NaN o SKIP, nunca cero ni PASS.
- Todo parámetro vive en el registro: `data/inputs/input_registry.csv` (con `editable_by` y `capex_method`) más el libro de demanda `data/inputs/demand_parameters.xlsx`, que se fusiona al cargar el escenario con los mismos metadatos y checks. Un id no puede estar en los dos. Cero hardcodes en `src/`.
- Históricos y manifiestos del cliente solo en `data/raw/` (no versionado). Los resultados van a `outputs/` (no versionado).
- Inputs, cálculos y outputs separados. Escenarios, sensibilidades y checks automáticos (`python -m gls.checks`).
- Si cambia un input, indicar qué bloques y productos quedan afectados.
- En cada decisión, dar recomendación, alternativa principal y trade-off.
- Cada bloque se entrega con módulo, tests unitarios, notebook de validación, página del dashboard y test de integración.
- Al final de cada sesión, cerrar con un bloque "Para el registro del proyecto": decisiones, hipótesis y peticiones de información.

## Confidencialidad
Repositorio privado. No subir datos brutos del cliente ni documentos de la CAF o el MIT hasta que ALG lo autorice; el registro guarda la referencia a la fuente, no el documento.

## Documentación
- `docs/model_spec.md`: especificación v0.2 (arquitectura v5).
- `docs/context_update_2026-11-05.md`: acuerdos del chat de diseño del 05/11/2026 y peticiones abiertas.
- `docs/demand_model.md`: método de B1, cómo rellenar el libro de demanda y los históricos.
- `docs/context_prompt.md`: prompt de contexto para otra IA o sesión (actualizar al cerrar hitos).
- `docs/b2_model_spec.md`: especificación de B2 (motor de configuración de red); `docs/b2_network.md`: mapas Mermaid generados.
