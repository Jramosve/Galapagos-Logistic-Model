# B3: simulación operativa (SimPy), v0.1

Versión 0.1 (24/11/2026). Desarrolla el bloque B3 de `docs/model_spec.md` v0.2.

## 1. Qué hace
B3 simula **un año de operación** (`ops.sim.eval_year`, por defecto 2025) **por cada simulación de demanda** de B1, con la red de la alternativa (ServicePlan de B2). Es un modelo de eventos discretos en SimPy:
- los buques son procesos;
- los fondeaderos y muelles son recursos de capacidad 1;
- la carga llega cada día.

Devuelve el contrato `OpsResults` [sim, isla] y, aparte, la calibración, la traza de la simulación 0 y los parámetros pendientes. No modifica B1 ni B2.

## 2. Modelo
**Líneas** (`operations/patterns.py`). Cada rol de buque de B2 forma una línea: principal (rutas 1-2) y Ruta 3. Una línea tiene:
- calendario: intervalo entre zarpes y flota (`ops.sched.*`);
- carga en origen (`ops.load.*`) y ventana de recepción (`ops.reception.*`);
- velocidad, carga por escala y capacidad del buque;
- uno o varios patrones de escalas en el orden del recorrido.

Los feeders del hub no se simulan todavía en la v0.1.

**Despachador** (`operations/sim.py`):
- El zarpe k se programa en k·intervalo ± `ops.sched.departure_jitter_days` (±1 día, nota de los itinerarios).
- Necesita un buque que haya vuelto al origen con tiempo para cargar. Si no lo hay, el zarpe se retrasa.
- La espera del buque en Guayaquil sale del calendario y de la flota, no se impone.

**Carga:**
- La demanda mensual de B1 de esa simulación se reparte por días.
- En cada zarpe se embarca lo acumulado desde el zarpe anterior que sirvió a esa isla.
- Por encima de la capacidad del buque (`net.vessel.<tipo>.capacity_t`), el exceso espera al zarpe siguiente.

**Escalas:**
- Cola por fondeadero o muelle (un buque a la vez).
- Descarga = max(estancia mínima, t / productividad (`ops.prod.*`)).
- Después, la permanencia (`ops.dwell.*`; vacíos en Santa Cruz).
- La escala de retorno para vacíos en San Cristóbal (`ops.return_call.*`) se suma antes de volver.
- Navegación = distancia de la derrota del KML / velocidad.

**Extremo a extremo** de la carga de un viaje en una isla:
- medio = recepción/2 + (inicio de descarga − zarpe) + descarga/2 + camión;
- máximo = recepción + (fin de descarga − zarpe) + camión.

## 3. Salidas
| Campo | Cálculo |
|---|---|
| `e2e_days` [sim, isla] | Media ponderada por t; el máximo va en `extras["e2e_max_days"]` |
| `frequency_per_month` | Entregas / 12 |
| `port_hours`, `berth_occupancy` | Horas de buque en las escalas de la isla / 8.760 |
| `sailing_hours` | Horas de navegación de todos los viajes del año |
| `transshipments`, `moves` | t en fondeo / (contenedores por viaje de gabarra × t/contenedor); t / t por contenedor |
| `vessel_occupancy` | Carga / capacidad, media de los viajes |
| `contour_compliance` | Fracción de t cuyo plazo máximo ≤ `ops.contour.e2e_max_days` (20 d, supuesto; lo fija el cliente) |
| `p_gap_gt_autonomy` | Fracción de intervalos entre entregas > autonomía de perecederos (`ops.res.autonomy.perishable`, 10 d) |
| `fuel_t`, `yard_inventory_peak_t`, `dwell_days`, `abg_queue_hours` | NaN: faltan consumos, permanencia en patio y tiempos de inspección |

## 4. Calibración del comparador A (2025, 1.000 simulaciones)
| Indicador | Itinerario o SPTMF | Modelo |
|---|---|---|
| Zarpes de la ruta 1-2 al año | 28–29 | 28 |
| Intervalo entre zarpes | 13 d | 13,0 d |
| Rotación | 39 d | 38,4 d |
| Espera en Guayaquil hasta el embarque | 13,25 d | 14,8 d |
| Estancia en San Cristóbal (ida) | 1,75 d | 1,76 d |
| Estancia en Santa Cruz | 6,25 d | 6,27 d |
| Variabilidad de la carga por escala (CV), ruta 1-2 | 0,19 | 0,19 (emergente) |
| Ruta 3: intervalo / CV | 18 d / 0,23 | 18 d / 0,18 |

Check `B3.calibracion_itinerario` con una tolerancia del ±15 %.

## 5. Resultados del sistema actual (2025)
- Extremo a extremo medio: unos 13 d en Santa Cruz y 9 d en San Cristóbal.
- Plazo máximo: unos 23 d en Santa Cruz y 16 d en San Cristóbal. En la Ruta 3 llega a 28 d, por la ventana de recepción de 17 d.
- Casi todos los intervalos entre entregas (98 %) superan los 10 d de autonomía de los perecederos, porque el intervalo es de 13 d en la ruta 1-2 y de 18 d en la Ruta 3.

## 6. Para simular las alternativas APP (pendiente)
Por cada alternativa hacen falta:
- productividad de descarga de la opción de cada isla (`ops.prod.*`);
- días de carga y ventana de recepción en el origen (`ops.load.*`, `ops.reception.*`);
- velocidad, carga por escala y capacidad del buque nuevo;
- distancias desde la terminal nueva de Guayaquil.

Si el registro no fija el intervalo, se deriva de la demanda (365 × carga por escala / t al año). Si no fija la flota, se deriva de la rotación. La lista exacta por alternativa sale en el check `B3.alternativas_simuladas` y en el dashboard.

## 7. Limitaciones de la v0.1
- Un año por simulación: no simula la secuencia de años.
- Sin clima, sin colas de la ABG y sin camiones ni gabarras explícitos: están dentro de la productividad calibrada.
- Feeders del hub no simulados.
- Las islas que hoy reciben carga de dos rutas (Isabela con Isla de la Plata) se asignan a una sola.

## 8. Flota y calendario (`operations/fleet_opt.py`, página «B3 · Flota y calendario»)
Para la solución logística elegida y la demanda de diseño (año y percentil), el usuario fija **una** de las dos variables:
1. **Buque tipo** (capacidad C, velocidad): escalas N = max(⌈D·(1 + z·CV) / (C·u)⌉, ⌈365 / H_max⌉).
2. **Escalas al año o intervalo:** capacidad necesaria C = D/N · (1 + z·CV) / u, y el menor buque del catálogo (`data/inputs/operations/buques_tipo.csv`) que la cubre.

En los dos casos:
- intervalo H = 365/N;
- rotación R = carga en origen (t por escala / ritmo de carga) + navegación (derrotas del KML) + Σ escalas (descarga por productividad + vacíos + escala de retorno);
- buques n = ⌈R/H⌉.

Parámetros:
- D: demanda de la línea en el año y percentil de diseño;
- u: ocupación máxima (`ops.design.max_load_factor`, 0,85, supuesto);
- z: `ops.design.peak_z` (1,28, P90);
- CV: serie SPTMF por ruta;
- H_max: `ops.contour.max_headway_days` (13 d, supuesto editable por el cliente);
- t/TEU: `net.unit.t_per_teu` (11,4, supuesto).

Los datos que faltan para una alternativa (productividad de descarga, ritmo de carga en la terminal nueva, distancias) los pide la página y no se rellenan solos.

**Exploración.** Recorre capacidades (500–7.000 t) × escalas (12–121 al año) y marca las combinaciones factibles. Sin costes, el óptimo es el mínimo de buques y, a igualdad, la menor capacidad total. La selección se valida con SimPy pasando intervalo, flota, días de carga y buque como overrides del registro.

**Transbordo en gabarra.** Por escala en fondeo calcula t, contenedores, viajes y horas de gabarra, horas/día necesarias con la flota de gabarras, días de buque fondeado al año y manipulación extra. Incluye un caso de prueba de descarga directa (× ritmo actual) que da el cambio de rotación, flota y días de buque.

Resultados del comparador (ruta 1-2):

| Caso | Buque | Escalas/año | Rotación | Buques |
|---|---|---|---|---|
| 2025, media, H_max = 13 d | Fusión | 29 (limita el servicio) | 23,8 d sin esperas | 2 |
| 2045 P90, H_max = 13 d | Fusión | 34 (limita la capacidad) | 25,9 d | 3 |

En 2045 P90, el transbordo supone unos 459 días de buque fondeado al año (52 % del tiempo de la flota), 4.900 viajes de gabarra y unos 9.800 contenedores manipulados dos veces.

## 9. Página del dashboard (24/11/2026)
Orden de lectura y de cálculo:
1. Alternativa, demanda (año y percentil) y línea.
2. **Flota y tipo de buque.** El usuario fija el buque o las escalas. Se muestra el desglose del número de buques: días en cada isla, rotación y buques = rotación ÷ intervalo, y la evolución de los buques necesarios año a año.
3. **Valores operativos por isla.** El ritmo de descarga es el mínimo entre la gabarra (nº × contenedores por viaje × t/contenedor ÷ ciclo) y los camiones (nº × t/contenedor ÷ ciclo), por las horas de trabajo al día (`fleet_opt.discharge_rate`).
   - Los valores por defecto reproducen las productividades calibradas: 20,7 h/día en San Cristóbal y 13,6 h/día en Santa Cruz (`ops.work_hours.*`), con un ciclo del camión de 140 min en Santa Cruz.
   - También son editables la permanencia, la escala de retorno, el ritmo de carga y la ventana de recepción.
4. **Simulación SimPy con esos valores:** indicadores, plazos por isla, flota en el tiempo y recorrido animado de un contenedor (PuertoGal → porteo → buque → gabarra → camión → desconsolidación → vacío de vuelta).
5. Transbordo en gabarra: horas de operación al año.
6. Tiempos reales de los buques según los itinerarios SPTMF.
7. Detalle técnico.

## 10. Visor del sistema (página «Resumen · visor del sistema», 24/11/2026)
- Reproduce un año simulado (SimPy, una simulación con traza, demanda media del escenario) de una solución o de dos lado a lado con el mismo reloj: buques por las derrotas del KML, escalas, espera y carga en Guayaquil, gabarras (fondeo → muelle) y camiones (muelle → patio) durante cada descarga.
- Velocidad de 1 hora a 1 mes por segundo. A velocidades bajas gabarras y camiones se mueven a su ciclo real (`ops.barge.*.cycle_hours`, `ops.truck.*.cycle_minutes`); más rápido, su trayecto se ilumina mientras dura la descarga. Sin ciclo conocido (camión de San Cristóbal) solo se ilumina la carretera.
- Panel por isla: días desde la última descarga frente a la autonomía de perecederos (`ops.res.autonomy.perishable`) y toneladas descargadas en el año; tabla de buques con lo que hace cada uno y la carga a bordo; viajes de gabarra = t descargadas ÷ (contenedores por viaje × t/contenedor).
- La traza de `sim.simulate(record_trace=True)` añade los tramos de navegación (`stage = "Tramo"`, desde, hasta, t a bordo) y, en cada escala, el nodo, la ventana de descarga y las t; no entra en los resultados.
- Soluciones con datos de diseño pendientes: la página pide esos valores (no se inventan); las líneas sin datos quedan sin animar y se indica. Los feeders del hub (C) aún no se simulan.
- Leaflet 1.9.4 (licencia BSD-2) va incluido en `app/assets/leaflet/`, sin depender de un CDN; las imágenes de satélite son de Esri (necesitan internet).

## 11. Solución definida, dos líneas en paralelo y mínima espera (24/11/2026)
- **Solución definida.** La combinación que se arma en B2 queda como solución activa del dashboard (`st.session_state["solucion"]`); B3 y el visor la leen. Los widgets recuerdan su valor al cambiar de página (`lib.sticky`). El visor está al final del menú y muestra la solución definida con la flota de B3 (`st.session_state["flota"]`), con la opción de compararla con una alternativa predefinida.
- **Dos líneas en paralelo.** Rutas 1-2 y Ruta 3 se dimensionan a la vez, cada una con su buque, su intervalo máximo (Ruta 3: 18 d, itinerario SPTMF) y su variabilidad de carga, y se simulan juntas.
- **Tiempo en Guayaquil por productividades.** Carga = carga por escala ÷ productividad de carga; descarga del retorno = carga por escala ÷ productividad de descarga (vacía: no se suma). En cada isla, carga ÷ ritmo de descarga (mínimo entre gabarra y camiones por las horas de trabajo).
- **Mínima espera** (`fleet_opt.solve_min_wait`, modo por defecto): con el buque fijado, menos buques y, a igualdad, menos días de buque parado al año. Espera en Guayaquil por viaje = buques × intervalo − rotación. Ocupación media mínima por escala (criterio de diseño por validar, 0,5 por defecto) para que la espera no baje a base de escalas casi vacías.
- Resultado con la flota actual (2025, P50): rutas 1-2 con 2 Fusión y 32 escalas, espera ≈ 0,1 d por viaje. Ruta 3: rotación de 20,7 d frente a un intervalo máximo de 18 d, así que hacen falta 2 buques y uno espera unos 14 d por viaje; la palanca son los 8,1 d de carga en Guayaquil. Capacidad del buque de la Ruta 3 pendiente.

## 12. Flota actual como punto de partida (ALG, 24/11/2026)
- Base del modelo: rutas 1-2 con **Fusión e Isla de la Plata** (`ops.sched.principal.caraguay.G0.fleet` = 2), rotación **Guayaquil – San Cristóbal – Santa Cruz – Guayaquil** sin escala de vacíos en San Cristóbal (`ops.return_call…` = 0); Ruta 3 con **Isabella y Paola**. Intervalos del itinerario: 13 d y 18 d.
- Discrepancia con el itinerario SPTMF del 12/11/2026: 3 buques (Fusión 3, Isla de la Plata, RS Pioneer) y escala de vacíos en San Cristóbal de ≈4,5 d. Se guarda como objetivo de calibración (`ops.itin.r12.fleet`, `ops.itin.r12.sc_return_call`): el check `B3.calibracion_itinerario` simula el comparador con esa configuración (`operations_checks.ITINERARY_SETUP`) y sigue dentro de ±15 %. RS Pioneer fue el buque con más carga en 2025 (11 escalas, 32.200 t): hay que confirmar con ALG si sigue en la ruta.
- B3 arranca en el modo **«Flota actual»** (`fleet_opt.evaluate_fleet`): buques y calendario fijados; cumple si buques × intervalo ≥ rotación; con capacidades desconocidas (Isla de la Plata, Isabella, Paola) no se juzga si la carga cabe.
- Resultado 2025 (P50): rutas 1-2, rotación 19,7 d frente a un ciclo de 26 d (2 × 13): 6,3 d de espera en Guayaquil por viaje. Ruta 3, rotación 21,2 d frente a 36 d (2 × 18): 14,8 d de espera.

## 13. Hub de Baltra y feeder (25/11/2026)
- Con hub, el buque principal hace Guayaquil → Baltra → Guayaquil y descarga en el hub la carga de todas las islas. **Un feeder único** (ALG, 25/11/2026) sale del hub y reparte por todas las islas en un recorrido triangular, en el orden de menor distancia con las derrotas del KML: Baltra → San Cristóbal → Floreana → Isabela → Baltra (218 nm). Santa Cruz va por el cruce del canal (sin tiempo propio todavía: `ops.crossing.*` pendiente).
- **Acoplamiento en SimPy:** la carga de las islas en feeder no se entrega en el hub; queda en un stock por isla (lotes con la fecha de disponibilidad y la recepción en PuertoGal). El feeder, al zarpar, toma del stock por orden de llegada hasta su capacidad. El plazo hasta el patio incluye la recepción, el buque principal, la espera en el hub, la carga del feeder, la travesía y la descarga en cada isla.
- **Feeder sincronizado con el troncal (Javi 16/12/2026, `ops.feeder.sync` = 1):** el feeder empieza a cargar en el hub en cuanto el troncal termina de descargar carga nueva (más la verificación ABG y la desratización si el hub es insular) y zarpa al acabar, nunca antes de la frecuencia desde su zarpe anterior. Con 0 sale por su propio calendario con lo que haya en el hub (antes: así, y la carga esperaba de media medio intervalo en el hub). Una isla servida por feeder no se abastece hasta que el feeder descarga en ella: en la traza, la escala del troncal en el hub lleva en `islands` solo las islas que se abastecen allí (Santa Cruz por el cruce del canal) y en `hub_islands` las que siguen en feeder. Efecto (base, 2035, frecuencia 13 d, 20 simulaciones): San Cristóbal pasa de ~19 a ~12 d en las cadenas 2 y 3, e Isabela y Floreana de ~18 a ~9 d en la cadena 4.
- **Simulador (visor):** usa la misma flota que el Resumen y Comparar (la fijada por el usuario o la que dimensiona el modelo para la alternativa), así que el feeder tiene buque y se anima; los días sin recibir carga de cada isla cuentan solo las descargas en la isla.
- Ids: `ops.sched|load|loadprod.feeder.baltra_hub.<opción del hub>`, `ops.prod.feeder.<nodo>.<opción>` (una productividad por isla), buque `net.vessel.feeder.*`. Todos pendientes en el registro: se fijan en B3.
- B3 dimensiona el feeder como una línea más (por defecto, escalas mínimas que cumplen el intervalo máximo y buque a medida de la capacidad necesaria). El mapa del contenedor sigue la cadena completa: buque principal → espera en el hub → feeder → gabarra → camión, y el vacío de vuelta.
- Con valores de prueba (no son datos): un feeder de ~1.800 t cada 12,6 días basta (rotación 3,8 d, uso del 30 %); San Cristóbal pasa de unos 9 días hasta el patio a unos 18,5 por la espera en el hub; Isabela y Floreana, unos 20.

## 14. Auditoría del 25/11/2026: qué se ha corregido
- **Variabilidad de la carga por escala:** el «observado» (0,19 rutas 1-2; 0,23 Ruta 3) es una aproximación por buque y mes de la serie mensual SPTMF, no pesos por escala, y el modelo solo la genera con el remuestreo del histórico mensual (`data/raw`, no versionado: sin él da 0,10 y 0,09). Sale de la calibración del itinerario y pasa a un check propio, `B3.variabilidad_por_escala`, siempre en WARN («sin calibrar»). Su test se salta si no hay histórico. No se añade ruido para cuadrarla. Para calibrarla: pesos por escala con fecha (petición `sptmf.carga_por_escala`) y un modelo de llegadas por envío (recomendación de la fase 1A).
- **Sumas con datos desconocidos:** la demanda anual por isla (orquestador) y la mensual de B3 usan `np.sum`: un dato de entrada desconocido deja el total en NaN, no en cero.
- **Semillas:** B1 usa la del escenario y B3 `ops.sim.seed` (números aleatorios comunes entre alternativas); las dos se imprimen y B3 la anota en sus notas.
- **Consolas de Windows (cp1252):** los comandos `gls.orchestrator` y `gls.checks` ya no se rompen al imprimir «σ».
- **Diseño de capacidades y bucle de flota:** el diseño figura como stub en `RunResult.stubs` y el bucle B2 ↔ B3 se declara como no optimizador hasta tener B4.
- **README:** tabla de estado real por bloque.

## 15. Tamaño de buque como resultado (25/11/2026)
El tamaño del buque no es un input: depende de la solución (concentrador a Baltra, un buque por isla, feeder). B3 calcula la capacidad necesaria de cada línea con la carga proyectada de B1, el intervalo máximo entre escalas (`ops.contour.max_headway_days`; Ruta 3: `ops.contour.ruta3.max_headway_days`) y la ocupación y el margen de diseño (`ops.design.*`), y elige el menor buque candidato de su tipo (`data/inputs/operations/buques_tipo.csv`) que la cubre y cabe en los puertos de su ruta (`net.node.<nodo>.draft_m` y `.max_loa_m`; `fleet_opt.port_fit`). Sin candidato válido usa un buque a medida (teórico). La hoja `docs/datos_diseno_opciones.xlsx` pide criterios, límites de puerto, productividades y buques candidatos, no buques de diseño.

## 16. Recepción por tipo de carga en la terminal nueva (Javi, 16/12/2026)

Módulo `operations/reception.py`. Se aplica a las líneas que salen de la terminal nueva de PuertoGal (alternativas 3 a 6,
rutas 1-2 y Ruta 3); la operación actual sigue con su ventana calibrada (`ops.reception.*.caraguay.G0`). Sustituye a las
ventanas sueltas de la terminal nueva (`ops.reception.*.gye_terminal_nueva.*`, 5 y 10 días), que se retiran del registro.

- Regla (parámetros `ops.recv.*`, Assumption ALG, editables en «B3 · Operación»): la terminal recibe la carga de una escala
  durante `ops.recv.window_days` días (7) y el buque zarpa al cierre del último día. Pesada (cemento y ferretería) los días
  1–3, media y general los días 4–5, refrigerada el día 6. Qué categorías van en cada grupo: `secuencia_carga.csv`.
- Convención: el día d va de d−1 a d y la carga de un tipo llega repartida por igual en sus días. Espera media en patio de un
  tipo = ventana − (primer día − 1 + último día) / 2: 5,5 d la pesada, 3,0 d la media, 1,5 d la refrigerada.
- Extremo a extremo: la espera media en origen es la media de las esperas ponderada por toneladas (≈3,9 d con la
  composición de B1) en lugar de ventana / 2; el máximo usa la ventana completa (la carga pesada del día 1).
- Patio: inventario de una escala = lo recibido hasta ese momento, que se vacía en el zarpe; si el intervalo entre salidas
  es menor que la ventana, se suma lo que ya ha entrado para la escala siguiente. `OpsResults.dwell_days` y
  `yard_inventory_peak_t` [sim, isla] dejan de estar en NaN para las islas servidas desde la terminal nueva.
- B4: el patio de la terminal nueva = punta del ciclo con la demanda de diseño (`extras["reception_lines"]`) × factor punta
  / (densidad × utilización) × bruto/neto, en lugar de t/día × permanencia. Sigue en NaN mientras falten densidad,
  utilización, bruto/neto y factor punta.
- Carga refrigerada: B1 no la separa. Sin `ops.recv.reefer.share` (pedida en data_requests) viaja con la carga media.

## 17. Consolidación en PuertoGal (Javi, 16/12/2026)

La carga llega suelta a PuertoGal y se consolida en contenedores desde que entra. Hoy: unos 2 contenedores/h ≈ 26 t/h
durante 8 h al día (`ops.consol.t_per_hour`, `ops.consol.hours_per_day`; una cuadrilla equivalente, `ops.consol.crews`).
Es el principal cuello de botella de hoy: 208 t/día de capacidad frente a ~240 t/día de carga media en 2025 (utilización
1,15; 1,34 en 2045). Que hoy funcione indica más horas o más gente de lo indicado: dato a confirmar.

- Terminal nueva (regla de recepción, §16): se consolida por orden de llegada a la capacidad de las cuadrillas (fluido).
  Ritmo necesario para acabar cada escala antes del zarpe = máx. sobre s de (carga que entra desde s) / (ventana − s), y
  nunca menos que la carga media por día. Con la regla por defecto, 0,63 × carga por escala / 4 días: la ventana
  concentra el trabajo, así que pide más ritmo que la media diaria.
- `ops.consol.auto` = 1: el modelo pone las cuadrillas enteras que hacen falta (sin retraso del zarpe). 0: las de hoy,
  repartidas entre líneas por toneladas; el zarpe se retrasa lo que tarde en acabar (`Line.origin_delay_days`, se suma a
  la espera en origen y al máximo); si la carga supera la capacidad, la línea no se simula (NaN y nota).
- Operación actual (Caraguay): solo se informa la utilización; la calibración con los itinerarios SPTMF ya lo incluye.
- Salida: `OpsResults.extras["consolidation"]` por línea (t/día, t por escala, ritmo necesario, cuadrillas, capacidad,
  retraso). Pendiente para B4: coste de las cuadrillas (personal) y superficie de consolidación.
