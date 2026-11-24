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
