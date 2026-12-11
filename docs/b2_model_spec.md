# B2: alternativas logísticas, infraestructura y configuración de red (D5)

Versión 0.1 (23/11/2026). Este documento desarrolla el bloque B2 de `docs/model_spec.md` v0.2 y prevalece sobre él en lo que se refiere a B2.

## 1. Qué hace B2
B2 convierte una **configuración**, es decir, una combinación de decisiones independientes, en un **plan de servicio** para B3–B6. Comprueba primero que la configuración es física y regulatoriamente posible. Después calcula:
- los nodos y enlaces activos;
- la ruta de cada isla y los flujos por enlace;
- escalas, frecuencia, rotación y flota preliminar;
- gabarras y cruce del canal;
- las necesidades de infraestructura y la capacidad requerida por nodo;
- las condiciones que aplican y los parámetros pendientes.

No hay escenarios codificados. **Desde el 11/12/2026 (ALG) hay seis alternativas de inversión, cada una con tres tipos de buque** (18 casos en `alternatives.csv`, columnas `alternativa` y `buque`): 1 operativa actual, 2 puerto concentrador en Baltra con Guayaquil como hoy, 3 mejora en PuertoGal, 4 mejora en PuertoGal + adecuación de muelles en San Cristóbal y Santa Cruz, 5 Baltra + mejora en PuertoGal, 6 PuertoGal + muelles + transbordo interislas en San Cristóbal (sin Ruta 3; `ruta3=feeder_desde_sc`); buque multipropósito (el tipo de la flota actual), RoRo o LoLo. Son viables 12: en las alternativas 1 y 3 la descarga sigue siendo en fondeo y ni el RoRo ni el LoLo pueden transbordar allí, y en la 2 Caraguay no tiene rampa ni grúa (1-RORO, 1-LOLO, 2-RORO, 2-LOLO, 3-RORO y 3-LOLO quedan fuera del menú, `menu` = 0). Los ids de los casos son `<alternativa>-<MP|RORO|LOLO>` y la familia es el número de la alternativa. El modo técnico de B2 sigue permitiendo cambiar decisiones a mano sobre un caso de partida.

B2 **no modifica la demanda de B1**. Recibe la carga de entrada anual por isla de dos maneras:
- la media de las simulaciones del año base, para calibrar;
- la demanda de diseño de la fase de dimensionamiento del orquestador (año punta al percentil de capacidad), que es la única excepción a la regla de "percentiles solo en B7".

## 2. Datos (todos en `data/inputs/network/`, con fuente y estado)
| Tabla | Contenido |
|---|---|
| `nodes.csv` | 14 nodos: PuertoGal, Caraguay, terminal nueva en Guayaquil, fondeos, muelles y zonas de desconsolidación de cada isla, Puerto Ayora y el hub de Baltra. `existing` = 0 si es infraestructura nueva. |
| `links.csv` | 29 enlaces dirigidos. Modos: `maritimo_principal`, `maritimo_feeder`, `maritimo_ruta3`, `gabarra`, `terrestre` y `cruce_canal`. `ORIGEN` es el puerto de Guayaquil que fija la decisión `guayaquil`. |
| `decisions.csv` | 9 decisiones y 34 opciones. Cada opción tiene un rol, el nodo donde para, el tipo de transferencia, los nodos y enlaces que activa, lo que **ofrece** (`provides`, en forma `capacidad@nodo`), lo que **exige** (`requires`) y si supone inversión. |
| `vessel_types.csv` | Tipos de buque: multipropósito (flota actual), LoLo, RoRo, feeder y Ruta 3. Para cada uno: unidades que admite, qué exige en el origen y en atraque directo, y si puede transbordar en fondeo. |
| `rules.csv` | Reglas explícitas: R03–R08 y R13–R16 marcan combinaciones inviables y S01–S05 las que requieren estudio. |
| `routes.csv` | Ruta de cada isla (secuencia de enlaces) y retornos, con la condición que la activa. |
| `alternatives.csv` | Los 18 casos alternativa × buque (ALG 11/12/2026); `menu` = 1 en los 12 viables. |
| `data_requests.csv` | Datos pendientes, generados por el motor (D2). |

Los parámetros numéricos viven en el registro (`input_registry.csv`), con estos patrones de id:
- `net.vessel.<tipo>.payload_t | speed_kn | availability | draft_m`
- `net.dist.<nodo>.<nodo>.nm` (simétrico)
- `net.node.<nodo>.draft_m | capacity_t_year`
- `ops.time.port.<rol>.<nodo>.<opción>`
- `net.barge.<flota>.capacity_t | count`
- `ops.barge.<fondeo>.cycle_hours`
- `ops.offshore.work_hours_per_day`
- `ops.crossing.<a>.<b>.capacity_t_day`

**Un id ausente del registro da NaN** y queda en `pending_inputs`. Nunca se rellena.

## 3. Decisiones independientes
| Decisión | Opciones |
|---|---|
| `itinerario` | multiescala (un viaje descarga en San Cristóbal y Santa Cruz). Punto a punto y mixto eliminados el 11/12/2026 |
| `guayaquil` | G0 actual (PuertoGal + Caraguay) · G1 terminal RoRo · G2 multipropósito (también para LoLo). La terminal nueva (G1, G2) está **en PuertoGal** (ALG, 24/11/2026): la carga sale del mismo recinto, sin porteo a otra terminal; el buque sale al río y entra en la derrota de Caraguay (posición del muelle supuesta en el frente fluvial del polígono de PuertoGal del KML) |
| `buque_principal` | multipropósito (flota actual) · LoLo (sin grúas) · RoRo |
| `op_sc`, `op_sz` | offshore actual · atraque directo · rampa RoRo; en Santa Cruz, además, cruce desde el hub |
| `infra_sc`, `infra_sz` | ninguna · mejora del muelle (multipropósito) · rampa RoRo (RoRo) · muelle con grúa (LoLo) |
| `hub` | ninguno · Baltra LoLo · Baltra RoRo · Baltra multipropósito |
| `ruta3` | actual paletizada · feeder desde el hub · alternativa 6 (hub insular, sin Baltra, regla R16): feeder desde San Cristóbal, desde Itabaca o desde Puerto Ayora, con almacén en el hub y atraque directo del feeder en Puerto Villamil y Puerto Velasco Ibarra |
| `origen_ruta3` | mismo terminal que el buque principal · Caraguay (StoreOcean eliminado el 11/12/2026). Con una terminal **solo RoRo** en PuertoGal (G1), la carga paletizada de la Ruta 3 no se atiende allí y sigue saliendo de Caraguay (regla R13); con G2 (multipropósito) puede salir de la terminal nueva. Los enlaces `maritimo_ruta3` resuelven `ORIGEN` con este muelle (`NetworkTables.ends`); sus parámetros de operación son los de la operación actual de ese muelle (`origin_option`: G0 en Caraguay) |
| `flota_transbordo` | gabarras actuales (gabarras nuevas eliminadas el 11/12/2026) |

Con las opciones del 11/12/2026 hay 27.648 combinaciones técnicas; solo 18 son casos del modelo (12 viables).

## 4. Compatibilidad
Estados, de más a menos grave: **inviable > requiere_estudio > condicionado_inversion > viable**. El plan lleva el más grave en `status` y todos los que aplican en `conditions`.

Una configuración es **inviable** si se cumple cualquiera de estas condiciones:
1. Una opción no existe o falta una decisión.
2. Se cumple una regla de `rules.csv` marcada como inviable.
3. Alguna isla no tiene ruta modelada, o tiene más de una.
4. Una capacidad exigida no la ofrece ninguna opción elegida. Las exigencias salen de dos sitios:
   - de las opciones (p. ej. atraque directo en San Cristóbal exige `atraque_directo@sc_muelle`, que ofrece `infra_sc`);
   - de los buques en cada nodo de su ruta (p. ej. RoRo exige `rampa_roro` en el origen y en cada atraque; LoLo exige `grua_lolo`).
5. Un buque que no puede transbordar en fondeo (RoRo, LoLo sin grúas) tiene un fondeo en su ruta.
6. El calado del buque supera el disponible en un nodo. Solo se comprueba cuando se conocen los dos calados; mientras tanto, los calados quedan como datos pendientes.

Una configuración es **dominada** si incluye una inversión cuyas capacidades nada utiliza, como una rampa RoRo en una isla que sigue operando en fondeo. Se marca en `redundant` y la exploración la descarta.

La **matriz D4** tiene tres partes:
- las reglas;
- la matriz de pares de opciones (reglas de dos condiciones como máximo);
- la matriz de buques frente a capacidades.

Las incompatibilidades que dependen de tres decisiones o más solo aparecen en la evaluación completa.

## 5. Flujos y dimensionamiento preliminar
Cada fórmula devuelve NaN si le falta un parámetro.
- **Flujo por enlace** = Σ de la carga de entrada de las islas cuya ruta pasa por él. Los retornos (vacíos, residuos) quedan en NaN hasta tener `dem.out_coef.*` de B1.
- **Escalas/año** = t/año que transporta el buque / t por escala. **Frecuencia** = escalas / 12. **Intervalo** = 365 / escalas.
- **Rotación** = Σ estancias (origen y cada parada) + Σ distancias de los tramos / velocidad / 24.
- **Buques** = escalas × rotación / (365 × disponibilidad).
- **Feeders**: el ciclo de cada isla es 2 × distancia hub–isla / velocidad / 24 + estancia en el hub + estancia en la isla.
- **Gabarras por fondeo** = ⌈(t por escala / capacidad) × ciclo (h) / (estancia en fondeo (d) × horas de trabajo al día)⌉. El resultado se compara con las disponibles.
- **Cruce del canal**: utilización = t/año / (capacidad diaria × 365).
- **Capacidad requerida por nodo** = t/año que llegan al nodo. Se compara con `net.node.<nodo>.capacity_t_year`.

## 5 bis. Itinerario mixto
Se evalúa cada itinerario puro y se une el resultado:
- se dimensiona cada uno con su parte de la carga de la ruta 1/2 (f y 1 − f);
- se suman flujos, escalas y buques-día;
- la Ruta 3 se cuenta una sola vez.

Las escalas totales no dependen de f (carga / carga por escala); la rotación y la flota sí. La calibración usa las escalas totales, así que funciona aunque f esté pendiente. Los comparadores A2 (f = 0) y A3 (f = 1) acotan el resultado.

## 6. Salida: `ServicePlan` (contrato ampliado, compatible con B3–B6)
- `alternative` (id de la configuración) y `family` (A–D);
- `config`, `status`, `conditions`, `violations`, `studies` y `redundant`;
- `origin`, `active_nodes`, `active_links` y `routes`;
- `legs`, cada uno con enlace, modo y t/año en el año base y en diseño;
- `vessels`, con rol, tipo, islas, t/escala, escalas, intervalo, rotación y buques;
- `frequency_per_month` y `cargo_unit`;
- `intra_island` (gabarras y cruce);
- `node_flows_t` e `infra_needs`;
- `calibration`, `notes` y `pending_inputs`.

## 7. Calibración con 2025 (configuración A)
| Rol | Modelo | Observado (SPTMF 2025) | Desviación |
|---|---|---|---|
| Buque principal (Santa Cruz y San Cristóbal) | 79.900 t, 28,0 escalas | 82.700 t, 29 escalas | −3 % |
| Ruta 3 (Isabela y Floreana) | 7.640 t, 18,9 escalas | 4.455 t, 11 escalas | **+72 %** |

El reparto provisional por isla (Isabela 8,5 %) no cuadra con la carga observada de la Ruta 3. Hay dos explicaciones posibles: el buque principal también descarga para Isabela, o el reparto está mal. Es un dato que hay que pedir (`reparto.isla.sptmf`, `buques.ruta`). El check `B2.calibracion_escalas_2025` lo avisa.

## 8. Uso
- Escenario (`data/scenarios/*.yaml`):
  - `alternatives: [1-MP, 2-MP, 3-MP, 4-MP, 4-RORO, 4-LOLO, 5-MP, 5-RORO, 5-LOLO, 6-MP, 6-RORO, 6-LOLO]` (solo casos de `alternatives.csv`; `network_configs` eliminado el 11/12/2026).
- `python -m gls.network [--explorar] [--escenario X]` genera:
  - `outputs/b2_red_AAMMDD.xlsx` (D2–D4, resultados y flujos);
  - `docs/b2_network.md` (D1, mapas Mermaid);
  - `data/inputs/network/data_requests.csv`.
- `python -m gls.checks base` incluye `B2.tablas_red`, `B2.tiempos_en_islas`, `B2.configuraciones` y `B2.calibracion_escalas_2025`.

## 9. Limitaciones de esta versión
- La Ruta 3 integrada solo se modela con transbordo offshore en San Cristóbal y en Itabaca.
- Con hub, San Cristóbal se sirve en feeder, con transbordo o con atraque directo; la rampa RoRo para feeders no está modelada.
- Un único tipo de feeder, y la misma flota de gabarras para todos los fondeos. Isabela y Floreana usan en realidad barcazas de agentes locales sin OPC, así que su cálculo de gabarras es solo orientativo.
- Gabarras: capacidad en contenedores × t por contenedor; la ventana es la descarga sin la carga de vacíos.
- Sin restricciones de marea, de ventana horaria ni del canal de acceso de Guayaquil: eso corresponde a B3.
- La iteración de flota con B3 (`net.fleet.max_iterations`) sigue en una sola iteración hasta que B3 sea real.

## 10. Distancias entre puntos de una misma bahía (25/11/2026)
Las derrotas del KML de ALG van entre fondeaderos (F1–F4) y muelles concretos. Si el registro no tiene la distancia de un muelle a otro punto, el modelo usa la del fondeo de la misma bahía (misma isla, a menos de 2 km: `network_tables.same_bay` y `dist_ids`), p. ej. muelle de Puerto Baquerizo – Isabela = fondeo de San Cristóbal – Isabela (82,6 nm). Antes, la combinación atraque directo en San Cristóbal + feeder desde Baltra se quedaba sin distancia aunque el KML la tuviera.
