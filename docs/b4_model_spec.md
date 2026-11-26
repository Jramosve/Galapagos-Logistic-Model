# B4 Costes — especificación (v0.1, 26/11/2026)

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
| `capex_structure.csv` | 76 partidas: Infraestructura (infraestructura general, atraques, superficies por tipo de carga, edificios), Equipamiento, Terreno y Costes indirectos. Cada una con unidad, cantidad (`qty_key`), método (paramétrico/fijo), emplazamientos, condición de activación (`requiere`), vida útil y actor |
| `opex_structure.csv` | 87 líneas: tramos continente, marítimo e islas con COGS (Personnel expenses, Repair and maintenance, Utilities & fuel, Other operating expenses), Overheads por sociedad y el margen del armador. Cada una con comportamiento (fijo/semifijo/variable), driver (`driver_key`, `qty_factor`), naturaleza (coste real/transferencia) y actor |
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

## 10. Pendiente
Calendario de inversión por fases; cantidades de diseño que faltan (potencia, edificios, equipos) a partir de B3;
drivers de horas de equipo, energía, agua, ABG y residuos; reparto de overheads entre tramos; reparto por actor según
el perímetro (B5).
