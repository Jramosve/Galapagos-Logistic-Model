# B4 Costes — especificación (v1.0, cierre del 30/11/2026)

## 1. Qué hace
Calcula el CapEx y el OpEx de una configuración de red (B2) con su operación (B3) y su demanda (B1), por **línea de coste,
simulación y año**, en USD constantes. No decide nada: entrega el `CostFrame` a B5 (financiero) y a B7 (decisión).

```mermaid
flowchart LR
    S[Estructura de costes<br/>data/inputs/costs/] --> A[Activación<br/>structure.active_items]
    B2[ServicePlan B2<br/>decisiones y flujos] --> A
    A --> Q[Cantidades<br/>quantities.Sizing / Drivers]
    D[Design] --> Q
    B3[OpsResults B3<br/>escalas, días de mar, flota] --> Q
    B1[DemandCube B1<br/>t por año y simulación] --> Q
    R[Registro<br/>cost.capex.* · cost.opex.* · cost.qty.*] --> P[Costes unitarios<br/>sorteo por simulación]
    Q --> C[CostFrame<br/>sim × año × línea]
    P --> C
    C --> B5[B5 Financiero]
```

## 2. Estructura (decisión ALG, 26/11/2026)
| Archivo | Contenido |
|---|---|
| `capex_structure.csv` | 39 partidas (revisión ALG del 27/11/2026; antes 76): Infraestructura (infraestructura general, atraques, superficies por tipo de carga, edificios), Equipamiento, Terreno y Costes indirectos. Cada una con unidad, cantidad (`qty_key`), método (paramétrico/fijo), emplazamientos, condición de activación (`requiere`), vida útil y actor |
| `opex_structure.csv` | 37 líneas (revisión ALG del 27/11/2026; antes 87): tramos continente, marítimo e islas con COGS (Personnel expenses, Repair and maintenance, Utilities & fuel, Other operating expenses), Overheads por sociedad y el margen del armador. Cada una con comportamiento (fijo/semifijo/variable), driver (`driver_key`, `qty_factor`), naturaleza (coste real/transferencia) y actor |
| `cost_sites.csv` | Emplazamientos y cuándo se invierte en cada uno según las decisiones de B2 |
| `useful_life.csv` | Clase de vida útil → id del registro y si se repone |

Reglas: sin CapEx de flota (el tramo marítimo lleva el margen del armador, `cost.maritime.margin`, 30–40 %, que cubre el
fletamento o la amortización); sin inversión en Isabela ni Floreana; cemento ensacado; combustibles líquidos fuera del
perímetro; bioseguridad en obra en la pestaña de bioseguridad.

## 3. Activación
- Emplazamiento: `activa_si` con la sintaxis de B2 (`decisión=op1|op2`, alternativas con `||`). `por_decidir` (PuertoGal)
  y `nunca` (StoreOcean, Isabela, Floreana) no activan; el primero se anota.
- Partida: `requiere` vacío u `obra nueva` → siempre que el emplazamiento esté activo; una capacidad que las decisiones
  den en el nodo (`atraque`, `atraque_directo`, `rampa_roro`, `grua_lolo`, `almacen`, `paletizado`); `offshore`, `hub`,
  `mejora_muelle`; o una condición `decisión=opción`. Otro texto excluye la partida y la anota.
- Patio: solo el del tipo de carga del buque principal (RoRo → Ro-Ro/chasis; LoLo → contenedores; resto → carga general).
- Sin inversión en ningún emplazamiento (comparador A): tampoco costes indirectos.

## 4. CapEx
- **Directo:** coste unitario × cantidad. Coste unitario `cost.capex.<partida>.<sitio>` si existe, si no `cost.capex.<partida>`.
  Cantidad: `cost.qty.<partida>.<sitio>` (ingeniería) si existe; si no, la fórmula de su `qty_key`:
  - `yard_m2.*` = t/día de diseño del nodo × `ops.yard.dwell_days` × `ops.yard.peak_factor` / (`ops.yard.density_t_per_m2` ×
    `ops.yard.max_utilization`) × `ops.yard.gross_net`;
  - `quay_m` = `Design.berth_length_m` o `cost.design.<sitio>.loa_m` × `ops.berth.length_per_loa` (1,25) × `cost.design.<sitio>.berths`;
  - `n.barge` = gabarras de la opción de transbordo en el registro.
  El resto de claves (potencia, superficies de edificios, número de equipos…) se calcularán con B3 y el diseño; hasta
  entonces se pide la cantidad de ingeniería.
- **Indirectos:** % (`cost.capex.<partida>`) sobre su base (`pct_base`: categorías y, con `@islas`, solo las de las islas).
- **Calendario:** el CapEx inicial va al año anterior al inicio de la operación (`fin.horizon.start_year` − 1) hasta tener
  las fases (`cost.capex.phasing.*`, pendiente).
- **Reposición:** en cada múltiplo de la vida útil (`useful_life.csv`) dentro del horizonte, línea aparte `#rep`.

## 5. OpEx
- Línea = coste unitario `cost.opex.<línea>` × driver [sim, año] (× `qty_factor` si lo hay).
- Drivers implementados: `fixed`; `reg` (cantidad `cost.qty.<línea>`, escalada con la demanda si es semifija);
  `dem.t_year`; `ops.vessels`, `ops.calls`, `ops.sea_days`, `ops.port_days`, `ops.transshipments` (B3: año simulado,
  escalado con la demanda de cada simulación y año); `plan.drayage_teu`, `plan.t_third_party`, `plan.t_hub_santa_cruz`,
  `plan.n_barges`; `pct_capex:<categoría>` (por tramo); `pct_opex:<partida o líneas>`; `margin`.
- Pendientes (NaN con aviso): horas de equipo, kWh, agua, tratamientos ABG, residuos, km de camión en las islas.
- Margen del armador = `cost.maritime.margin` × (COGS marítimo + overheads del armador).

## 6. Incertidumbre
Cada coste unitario se sortea por simulación según su distribución del registro (`fixed` o `triangular`) con la semilla
`cost.mc.seed`, igual para todas las alternativas. Las cantidades heredan la incertidumbre de B1 y B3.

## 7. Contrato `CostFrame`
`lines` (una fila por línea: partida × emplazamiento o reposición, con tramo, categoría, partida, actor, naturaleza,
método, id del coste unitario, cantidad, estado y lo que falta) y `values[sim, año, línea]` en USD.
`total(kind, lens, **filtros)`: lente `sistema` sin transferencias; lente `actor` con todo. Una línea pendiente deja el
total en NaN. `df` da la vista larga de la especificación general.

## 8. Checks
- `7.capex_sin_doble_computo`: ninguna partida y emplazamiento con CapEx paramétrico y fijo.
- `B4.cobertura`: líneas pendientes (WARN mientras falten datos).
- `B4.estructura`: margen solo en el tramo marítimo, overheads por sociedad, ningún CapEx como transferencia.

## 9. Datos
- `docs/b4_estructura_costes.xlsx`: estructura para revisión (`python -m gls.config.sources.cost_structure`).
- `docs/b4_costes_unitarios.xlsx`: petición de costes unitarios, cantidades de ingeniería, vidas útiles y parámetros de
  diseño, con las alternativas en que se usa cada id (`python -m gls.config.sources.cost_inputs plantilla`; carga con
  `cargar <archivo>`).

## 10. Revisión de ALG (27/11/2026)
- ALG eliminó las partidas no relevantes o repetidas y dio costes unitarios con rango (bajo y alto se ordenan; triangular).
  Todo son costes unitarios: las cantidades salen del modelo o, mientras no las calcule, de ingeniería.
- Salarios en USD/mes (`USD/FTE/month`, `USD/crew/month`): el modelo los pasa a año (× 12). Las filas con unidad anual y
  valores de 500–750 se interpretan como mensuales (salario básico unificado 2026 = 482 USD/mes), por confirmar.
- Equipos: productividades (MHC 14 mov/h; grúa del buque 7 mov/h × 2,5 grúas; reach stacker 12 mov/h), mantenimiento
  por equipo (`cost.mr.<partida>`: MHC 2 %, RS 5 %, carretilla 1,5 %, tractora 5 %, plataforma 1,5 %) y vida útil por
  equipo (`net.life.<partida>.years`, punto medio del rango). Mantenimiento de equipos = Σ % del equipo × su CapEx.
- Número de grúas y reach stackers = movimientos anuales × punta (× movimientos por unidad) / (productividad × horas al
  año × utilización), con un mínimo de 1.
- Tarifa del terminal de un tercero (OX018) = USD por metro de eslora y día × eslora × días atracado (carga y espera en
  origen) de las líneas que salen de Caraguay público (G0) o StoreOcean.
- Mantenimiento y seguro del buque = % del valor del buque (`cost.vessel_value.<tipo>`).

- Aclaraciones del 27/11/2026: limpieza de casco en USD/m² de casco; combustible de gabarras en USD/t; reach stacker
  300.000–400.000 USD; tomas reefer por rack completo de 4 alturas; ingeniería y supervisión dentro de las contingencias;
  edificios de oficinas, inspección ABG y servicios a 525 USD/m² (450–600, tramo medio de oficina en Ecuador, benchmark
  débil); gabarras nuevas y empujadores vuelven a la estructura con el coste pendiente.

## 11. Cierre del bloque (30/11/2026)
**Cantidades por ratios (decisión ALG 30/11/2026).** Ninguna cantidad se pide por emplazamiento salvo el dragado de capital
(estudio del Bloque 2). Cada partida tiene una regla (`qty_key`):
| Regla | Cantidad |
|---|---|
| `yard_m2.*`, `soft_soil_m2` | Patio = t/día × permanencia × punta / (densidad × utilización) × bruto/neto |
| `quay_m` | Eslora del buque principal (`net.vessel.<tipo>.loa_m`) × 1,25 × atraques (`cost.design.berths.origen|isla|hub`) |
| `berths`, `ratio_berth:*` | Rampas = atraques; duques = atraques × duques por atraque |
| `n.fender` | Muelle / separación entre defensas + 1 |
| `n.mobile_crane`, `n.reach_stacker` | Movimientos anuales × punta / (productividad × horas × utilización), mínimo 1 |
| `ratio_tday:*`, `ratio_tday_n:*` | t/día de diseño del emplazamiento × ratio (edificios, frío, carretillas, tractoras, MAFI, camiones, racks reefer) |
| `ratio_site:*` | Por emplazamiento offshore (pantalán, boyas) |
| `gate_lanes` | t/día ÷ t/día por carril, mínimo 1 (también básculas) |
| `perimeter_m` | 4 × √(patio × superficie total / patio) |
| `one` | Un lote por emplazamiento (balizamiento, fumigación, lavado) |
| `reg` | Cantidad de ingeniería (`cost.qty.<partida>.<sitio>`): solo el dragado de capital |

**Salarios:** salario medio de referencia (`cost.wage.base_gye`) × nivel del puesto (`cost.wage.level.*`) × (1 + recargo de
Galápagos) × 12.

**Calendario de inversión:** el CapEx inicial se reparte a partes iguales en `cost.capex.construction_years` años que
terminan el año anterior al inicio de la operación; la reposición cae en el año en que vence la vida útil.

**Líneas condicionadas:** el transbordo en fondeo (cuadrillas, tripulación, mantenimiento y combustible de gabarras) solo
existe con operación offshore; el cruce del canal, solo con hub (`aplica_si`).

**Resultados:** página «B4 · Costes» (estructura activa, cobertura, CapEx y OpEx por tramo, calendario, resumen de los seis
escenarios) y columnas de CapEx y OpEx en «Comparar alternativas». Totales en NaN mientras falte un dato; columnas «con dato»
para seguir el avance. Petición de datos en `docs/b4_costes_unitarios.xlsx` (hoja «Pendientes», imprescindibles primero).

**Validación:** `notebooks/b4_validacion.ipynb` (activación, ratios, calendario, lentes) y tests en `tests/test_costs.py`.

## 12. Pendiente
Datos de la hoja «Pendientes» (29 imprescindibles: patio, consumos, atraques y esloras, equipos, plantillas del continente,
ratios de edificios, vidas útiles); valor de los buques y gabarras nuevas; dragado (Bloque 2). Flota de los escenarios sin
operación simulada (4) con el cálculo automático de flota. Residuos de retorno con los coeficientes de salida de B1. Reparto
por actor según el perímetro (B5). Faseado por disparadores de demanda (P75–P90) cuando se defina con B7.

## 13. Cifras en todas las alternativas (16/12/2026)
Javi pidió CapEx y OpEx ya en esta fase y aceptó rellenar lo que faltaba con referencias (decisión del 16/12/2026, frente a
la regla general de dejar NaN). Se añadieron 69 valores al registro con la fuente «Propuesta de Claude (16/12/2026) por
validar por ALG» (estado `supuesto`) o derivados de datos de Javi (`estimado`); la lista con su razón está en
`costes_propuestos_2026-12-16.xlsx` (carpeta del proyecto) para que ALG los corrija.
- **Dragado de capital y de mantenimiento excluido** (cantidades a 0) hasta la batimetría del Bloque 2; la cadena 4 se diseñó sin dragado.
- **Eslora de los buques que dimensiona el modelo** (RoRo, LoLo, a medida): semejanza geométrica con el multipropósito de hoy,
  eslora = 96,1 m × (capacidad / 4.924 t)^`cost.design.loa_scale_exponent` (1/3). Fija el muelle (× 1,25) y las defensas.
- **Muelle del feeder en Isabela y Floreana** (CX081) también en las cadenas 2 y 3: el feeder de Baltra atraca directo (Javi 16/12/2026).
- **Residuos de retorno** = t de entrada × `cost.ratio.waste_t_per_t_in` (0,10) hasta tener los coeficientes de salida de B1.
- **Carga general:** 4 t por izada (eslinga de 3–5 palés de 1 t) para contar grúas y reach stackers; con 1 t por izada el
  modelo pedía 5 grúas móviles por terminal.
- **Salidas:** «Inversión» = CapEx inicial con contingencias y recargo insular (sin reposiciones); «Operación» = OpEx del año
  en la lente de sistema; «Operación por t» = OpEx / carga P50 del año. Reparto por tramo: Guayaquil, transporte marítimo,
  Galápagos (con el recargo insular) y contingencias. En la vista Estándar sin estado de los datos.
- El orquestador aún no dimensiona la flota de las alternativas nuevas: su OpEx marítimo sale en la app (flota de
  `gestion.default_fleet`), no en `python -m gls.checks` (WARN `B4.cobertura`). El canon (OX066) es una transferencia y lo fija B5.

### 13.1 Notas de Javi al desglose end to end (16/12/2026)
- **Margen:** coste de operación end to end + 35 % (`cost.maritime.margin`) sobre el total de la cadena, no solo sobre el
  tramo marítimo (línea OX047, tramo `general`). No se calcula el coste por contenedor a la vez.
- **Consumos:** 7,5 t/día navegando y 2 t/día en puerto (SFOC del motor MAN B&W 7L27/38 de 3.190 kW del Paola).
- **Operativa actual en fondeo:** gabarras 1 M/año por las dos (OX036, fijo); cuadrillas 16 FTE y tripulación de gabarras
  6 FTE (lectura: 8 por isla y 3 por gabarra), con el recargo de Galápagos del 50 %.
- **Mantenimiento de infraestructura:** 0,5 % del CapEx (continente e islas).
- **Sin grúas móviles** (CX049, CX018) **ni equipos en las islas** (CX050–CX057 solo en PuertoGal; camiones de la isla
  subcontratados, OX063).
- **Hubs tratados igual:** sin coste propio de cross-dock (fuera OX080) ni stock de seguridad (fuera OX082); verificación
  ABG y desratización (OX081) en todos los hubs: Baltra (cadenas 2 y 3) y San Cristóbal (cadena 4).
- **Terminal nueva:** personal de estiba y operación propio (OX001B, 20 FTE); en Caraguay va en la tarifa del terminal.
- **Seguro de la carga** igual en todas las cadenas (OX067 en USD/t), en lugar del 1 % del CapEx.
- **Acarreo Baltra–canal:** litros extra por t de Santa Cruz que pasa por el hub (OX059B).
- **Mismos sorteos:** cada coste unitario se sortea con su propio generador (semilla + id), así los costes comunes salen
  idénticos en todas las cadenas.
- **Muelles (Javi 16/12/2026):** muelle nuevo (CX017) solo donde no hay puerto: terminal nueva de PuertoGal y hub de Baltra.
  En San Cristóbal y Santa Cruz se mejoran los muelles actuales (CX019, emplazamientos `sc_actual` y `sz_actual`) en
  **todas las alternativas, también la operativa actual**: 130 m por isla (propuesta por validar). La cadena 4 añade la
  adecuación para el atraque del troncal (pontón o rampa, CX080) y el hub de San Cristóbal.

## 14. IPC: USD reales y nominales (16/12/2026)

Javi pide tener en cuenta el IPC en costes e ingresos. B4 sigue calculando en USD reales (precios constantes) del año de precios de los
costes unitarios (`fin.cpi.base_year` = 2026). `gls.finance.prices` pasa a USD nominales con un índice común
(1 + `fin.cpi.rate`)^(año − 2026); `fin.cpi.rate` = 1,5 %/año (FMI, quinta revisión del EFF de Ecuador, 09/04/2026:
1,6 % en 2028 y 1,5 % en 2029–2031, prolongado constante). El mismo índice actualizará las tarifas e ingresos de B5, que
aún no existen: la brecha tarifaria en términos reales no cambia con el IPC, solo su expresión nominal.

- Resumen: gráfica del coste de operación 2028–2062 en USD nominales y reales, con la suma del periodo (nominal).
- Etiquetas (Javi 16/12/2026): «real» y «nominal». El resto de cifras de coste (tarjeta del Resumen, Comparar, Configurar,
  página B4, hojas «B4 Inversión» y «B4 Operación») son USD reales de 2026 y lo dicen (`lib.usd_real()`).
- Excel: hoja «B4 Senda anual (IPC)» con OpEx y CapEx por año en USD reales y nominales y el índice.
- Lo que falta da NaN (sin tasa o sin año base, el índice es NaN; nunca 0 %).
- Simplificación: tasa única. El FMI da 2,8 % en 2026 y 2,9 % en 2027; con 1,5 % desde 2026 el índice de 2028 queda
  ~2,7 % por debajo. Alternativa: senda año a año del FMI hasta 2031.

## 15. Coste de capital de los buques y CapEx agrupado (17/12/2026)

- **Problema (Javi):** la operativa actual, con cuatro buques y el transbordo en gabarras, salía a 119 USD/t, casi igual
  que el hub. Desde el 26/11 no hay CapEx de flota y el margen del 35 % debía cubrir la amortización; pero el margen es un
  porcentaje del coste operativo, no del valor de la flota, así que cuatro buques pagaban casi lo mismo que dos.
- **Cambio (propuesta, pendiente de la decisión de Javi):** línea OX029 «Coste de capital de los buques» =
  flota × `cost.vessel_value.<tipo>` × `cost.opex.OX029` (0,0937 = anualidad al 8 % en 25 años; equivale al casco desnudo
  de un buque nuevo), sin margen. `cost.maritime.margin` = 10 %, solo beneficio sobre los servicios propios.
- **Efecto (Base 2045, P50, 13 d, USD/t):** 1-MP 119 → 134; 2-MP 120 → 134; 3-MP 108 → 113; 4-MP 92 → 98.
- **CapEx agrupado:** columna `resumen` de `capex_structure.csv` con cinco grupos (infraestructura de muelle, de tierra,
  equipos de muelle, de tierra, costes indirectos y contingencias). Comparar y el Excel presentan la inversión por grupo;
  el detalle por partida sigue en el modo Avanzado y en la hoja «B4 Inversión».
