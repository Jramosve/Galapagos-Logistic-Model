# Actualización de contexto — 05/11/2026

Este documento recoge todo lo acordado en el chat de diseño (claude.ai) desde la sesión del 04/11. **Prevalece sobre CLAUDE.md y sobre docs/model_spec.md v0.1 donde haya conflicto.** Intégralo en CLAUDE.md conservando lo que ya acordaste con Javi en Claude Code: 87.000 t/año como base, estancia de 6 noches, visitantes en tres segmentos (64/33/3), Floreana aparte del reparto 60/29/11, tolerancias de los checks y prefijo `gov.` para los percentiles.

## 1. Correcciones de datos (OIM, LISS 01 Diagnóstico Situacional, nov. 2021)
1. **Las 77.000 t de OIM son una proyección para 2025, no un dato.** Serie del Gráfico 4 (p. 40; fuente MTOP/CGREG vía OIM):
   - Histórico: 2019 = 67.900 t; 2020 = 45.900 t (COVID).
   - Proyección OIM, solo de referencia y no para calibrar: 2025 = 77.000; 2030 = 84.300; 2035 = 92.500; 2040 = 101.600.
   - Implicación: 87.000 t en 2025 supone un 28% más que en 2019 (~4% anual). Esto choca con la "demanda plana" del acta del 26/10. **Decisión abierta: base de pesaje (neto o bruto) de las 87.000 t.** OIM 2019 es neto; el Gráfico 1 es bruto.
2. **Composición 2019 por categoría ABG** (Gráfico 1, p. 11, peso bruto, OIM sobre datos ABG): cemento 24%, víveres 16%, ferretería 13%, bebidas 12%, balanceado 8%, legumbres 7%, gas 6%, otros 15% (suma 101%: normalizar y registrar la normalización). Estado: estimado.
3. **Perfil mensual de contenedores 2019** (Gráfico 2, p. 11): diciembre 553 contenedores, septiembre 266; punta ≈ 11% del año; factor punta ≈ 1,35 (lectura aproximada del gráfico). Estado: estimado.
4. **Población flotante de OIM:** 5.550 habitantes equivalentes, 33.950 en total (conclusión B-4, p. 11). La nuestra (≈ 4.774) es menor; hay que explicar la diferencia. Petición a la CAF: Documento Temático 09 de OIM ("Estimación demanda SLG").
5. **GLP:** los cilindros viajan en la carga general (6% en 2019). Solo los combustibles líquidos van en una cadena aparte. Corrige CLAUDE.md.

## 2. Perímetro y actores
- Según el contexto del proyecto, el alcance inscrito en el RNAPP (15/08/2025) incluye el **servicio de transporte y logística a las islas**. Perímetro abierto; hipótesis de partida: sistema completo.
- Res. MIT-SPTM-2026-0119-R (RO 343, 07/08/2026): crea el Operador Portuario de Galápagos (OPG) bajo la SPTMF, con permiso de 5 años que caduca al adjudicarse la APP, y separación vertical OPG–navieras. OPG actual: Seporgalsa S.A., con permiso hasta el 31/12/2026.
- Pendiente con el MIT y D&O: si el concesionario absorbe las funciones del OPG (ingresos por tarifa) o cobra canon a un OPG separado.

## 3. Demanda
- Por tipología, partiendo de las **categorías ABG** (fuente de datos), agrupadas por driver:
  - Consumo (víveres, bebidas, legumbres, gas, otros): población equivalente × intensidad por categoría.
  - Construcción (cemento + ferretería = 37%): indicadores adelantados (permisos de los GAD, cartera de obra pública). **Nunca con la población.**
  - Balanceado: driver agropecuario (supuesto pendiente).
- **La intensidad se calibra por categoría, no sobre el total.** La cifra de 2,50 t por habitante equivalente es solo un agregado. La intensidad de consumo es ≈ 1,58 t por habitante equivalente (63% de 87.000 / 34.774; estimación propia con la composición de 2019).
- Las obras de la propia APP se modelan aparte de la tendencia.
- Visitantes: tres segmentos con la misma estancia (6 noches), pero **consumo por segmento propio**. La carga de los cruceros se asigna al puerto donde se aprovisionan.
- Salidas (vacíos, residuos, reciclables, chatarra) derivadas de las entradas mediante coeficientes, no por igualdad.
- Granularidad mensual. Monte Carlo en tres capas (drivers con Dirichlet y block bootstrap; regímenes de política; eventos de Poisson).
- Ayuda humanitaria de la Armada fuera del tráfico tarifado.

## 4. Gobierno de percentiles
- P50: caso base, comparador público-privado y Valor por Dinero.
- P10–P25: caso de financiadores.
- P75–P90: dimensionamiento de capacidad, por fases con disparadores de ampliación.
- Upside: banda de ingresos con reparto de excedentes.

## 5. Gobierno de inputs (nuevo)
Tres tipos, con un campo nuevo en el registro: `editable_by`.
| Tipo | `editable_by` | Ejemplos | Dashboard |
|---|---|---|---|
| Escenario | cliente | Crecimiento, régimen de visitantes, alternativa, requisitos de contorno, perímetro | Editable |
| Input ALG | ALG | Tarifas, costes unitarios de CapEx y OpEx de toda la cadena, densidades, factores de emisión, calibraciones | Visible, solo lectura, con fuente y estado |
| Calculado por ALG | ALG | Partidas fijas por alternativa y otros cálculos externos | Visible como dato de resultado |
- Los datos de islas (distancias, calados, restricciones) y de las soluciones de abastecimiento los aporta Javi como inputs.
- Pendiente: decidir si al cliente se entrega la herramienta desplegada o el código (afecta a la eficacia del bloqueo).

## 6. Tarifa y perímetro
- **Perímetro:** selector de escenario. Define qué CapEx, OpEx e ingresos son del concesionario y cuáles de otros actores. No cambia el coste del sistema, solo su reparto.
- **Tarifa:** la tarifa propuesta por ALG es un input bloqueado. La **tarifa de equilibrio** (la que alcanza la TIR objetivo o el DSCR mínimo) es un **resultado calculado**. Brecha = tarifa de equilibrio − tarifa ALG, que equivale a la necesidad de pago público.

## 7. CapEx (doble enfoque por partida)
Campo nuevo en el registro: `capex_method`.
- **Paramétrico:** coste unitario ALG × cantidad del modelo. Patio, muelle, equipos, áreas de inspección, flota.
- **Fijo por alternativa:** importe ALG para lo que no escala con el volumen. Abrigo, dragado inicial, accesos, rampa Ro-Ro (cero en las alternativas Lo-Lo).
- Sin solapamiento: total = suma de ambos. Override opcional con estimación de ingeniería y check de contraste paramétrico frente a ingeniería.
- **Patio:** Área = (t/día × días de permanencia × factor punta) / (densidad por tipo de carga × utilización máxima) × relación bruto/neto. Los días de permanencia salen de la simulación. Densidad, utilización y relación bruto/neto son inputs ALG.
- **Muelle:** eslora + holguras (≈ 1,25 m de muelle por m de buque en el ejemplo de Javi; **atención: no 0,8**). El número de atraques sale de la ocupación simulada.

## 8. Resultados
Tres bloques de resultados que confluyen en la decisión:
- **Operativos:** tiempo de extremo a extremo P50/P90 por isla, frecuencia y regularidad, ocupación de buques, muelle y patio, tiempo de permanencia, colas de inspección ABG, cumplimiento de los requisitos de contorno, P(intervalo entre llegadas > autonomía).
- **Financieros:** lente sistema (coste por t entregada e isla, asequibilidad, VAN del sistema) y lente APP (ingresos, CapEx y OpEx por actor, VAN, TIR de proyecto y accionista, DSCR, tarifa de equilibrio, brecha, Valor por Dinero frente al comparador). Sin ROI.
- **Ambientales:** emisiones GEI y locales, huella de infraestructura y dragado, riesgo de especies invasoras, riesgo de derrame, residuos exportados.
- **Valoración ambiental en tres capas:** (1) criterios excluyentes de la DPNG y la ABG antes de comparar; (2) monetización de CO₂ y contaminantes locales en la lente del sistema (precios sombra del MEF o la CAF, pendientes; no inventar); (3) multicriterio para bioseguridad, derrames, huella y exposición climática.

## 9. Resiliencia
Indicador secundario, no es el núcleo. Integrado en los requisitos de contorno: la autonomía actúa como restricción del nivel de servicio. Secos ≈ intervalo entre llegadas + 5–7 días (HI-EMA Hawái); perecederos con sensibilidad 7/10/14 días; disrupciones graves ~0,3 al año (estimación propia, prensa 2014–2026). Descarga actual de 12 a 15 días por buque (prensa 2023; estudio 2025), pendiente de verificar.

## 10. Método de desarrollo
Ver docs/model_spec.md v0.2: arquitectura v5 (sustituye a la v4), siete bloques, contratos, orquestador, stubs y checks.

## 11. Peticiones de información abiertas
- Equipo de la propuesta: base de pesaje y origen de las 87.000 t.
- CAF: Documento Temático 09 de OIM.
- ABG: carga 2023–2025 por categoría e isla, en serie mensual; método de índice de riesgo de invasoras.
- D&O: plazo máximo de la concesión; compatibilidad del perímetro con la Res. 0119-R.
- MEF/CAF: precios sombra del carbono y de los contaminantes locales.
- DPNG: zonificación y criterios excluyentes; estancia por segmento.
- Fuente del reparto de alojamiento 64/33/3.
