# B1 Demanda — método y uso (v0.1, 06/11/2026)

## Flujo
```
data/raw/historicos.xlsx ──► gls.demand.calibration ──► data/raw/calibracion_demanda_*.xlsx (revisión ALG)
   (cliente, no versionado)                                       │ se copian los valores revisados
                                                                  ▼
data/inputs/input_registry.csv  +  data/inputs/demand_parameters.xlsx  ──►  registro fusionado
                                                                  │
                                    escenario (YAML: régimen, overrides, históricos, nº de simulaciones)
                                                                  ▼
                                  B1 Monte Carlo ──► DemandCube ──► B7 abanicos ──► outputs/demanda_<escenario>.xlsx
```

## Ecuación
`t[sim, año, mes, isla, cat] = T0 · mix_c · d_c · I_driver(c)(sim, año, mes) · s_c,mes / 12 · ε(sim, mes, c) · r_i,c`

| Término | Qué es | Dónde se define |
|---|---|---|
| T0 | Base anual (87.000 t) | registro `dem.cargo.in.2025.total` |
| mix_c | Composición por categoría ABG | libro `dem.cargo.mix.share.*` (calibrada) o registro `dem.cargo.mix2019.share.*` |
| I_consumo | (R0·w_res·G_res + V·n/365·Σ s_seg·w_seg) / E0; 1 en el año base | crecimientos `dem.growth.*`, intensidades relativas `dem.int.rel.*`, reparto 64/33/3 |
| I_construcción, I_agro | (1 + g)^t | `dem.growth.construction`, `dem.growth.agro` |
| s_c,mes | Estacionalidad (media 1) | hoja `estacionalidad` |
| r_i,c | Reparto por isla | hoja `islas` (si no, reparto de la carga total por isla) |
| d_c, r_i,c aleatorios | Dirichlet | `dem.mc.dirichlet.alpha_mix`, `alpha_island` |
| ε | Block bootstrap de residuos mensuales | `dem.mc.bootstrap.block_months` + históricos en el escenario |
| Régimen | Techo de visitantes desde un año | hoja `regimenes`; escenario `policy_regime` = id o `aleatorio` |
| Eventos | Poisson por año, duración, impacto relativo por grupo | hoja `eventos` |
| Salidas | entradas × coeficiente | hoja `categorias` (`out_coef`) |
| m³ | t / densidad | hoja `categorias` (`density_t_m3`) |

Calibración por construcción, **por categoría**: en el año base todos los índices valen 1, así que el modelo reproduce T0 × mix_c y el reparto por isla (check 5, media de las simulaciones). La construcción nunca depende de la población.

## Cómo rellenar `demand_parameters.xlsx`
- Cada fila lleva `source`, `year`, `status` (verificado/estimado/supuesto) y `editable_by` (cliente/ALG). Sin ellos, los checks fallan.
- Celda vacía = sin dato: la capa se apaga y el check `demanda.capas_montecarlo` lo avisa. No rellenar con valores plausibles.
- Rangos: triangular (low = mín, high = máx); normal y lognormal (low/high = P5/P95).
- Un mismo id no puede estar en el CSV y en el libro.

## Históricos (`data/templates/historicos_carga_plantilla.xlsx`)
Hoja `carga`: `year, month, island, category, t, weight_basis, source`. Guardar el archivo relleno en `data/raw/` (no versionado) y apuntarlo desde el escenario con `demand_history`.

```bash
python -m gls.demand.calibration data/raw/historicos.xlsx
```
Genera un libro de revisión con composición, reparto por isla, estacionalidad y α en el mismo formato que `demand_parameters.xlsx`.

## Ejecución
```bash
gls-forecast base     # abanicos P10/P50/P90 por año, categoría e isla → outputs/demanda_base.xlsx
gls-check base        # incluye checks del libro, capas activas, calibración y crecimiento implícito
```

## Bases cargadas (11/11/2026)
Libro `Demand_Forecast.xlsx` de ALG (en `data/raw/`, no versionado):
```bash
python -m gls.config.sources.sptmf_workbook data/raw/Demand_Forecast.xlsx       # → historicos_sptmf.xlsx, escalas_sptmf.xlsx
python -m gls.demand.calibration data/raw/historicos_sptmf.xlsx --exclude 2020-2021
```
- Serie mensual agregada 2012–2025 (+ ene–sep 2026): estacionalidad agregada y bootstrap con bloques de 2 meses (ACF), sin 2020–2021.
- Población INEC: crecimiento 0,66 %/año (TCAC 2025–2035). Visitantes DPNG: triangular 1,1 / 3,7 / 4,8 %.
- `dem.growth.intensity`: tendencia de las t de consumo por habitante equivalente (neutra hasta que ALG decida).
- Validación: factor punta mensual simulado P50 1,36 / P90 1,55, frente a 1,35 (OIM 2019) y máximos SPTMF de 1,21–1,56.
- Escalas por buque y mes (`escalas_sptmf.xlsx`): base para B2/B3 (t por escala, frecuencia).

## Decisiones del 11/11/2026
- Base 2025 = 87.563 t (SPTMF, oficial). Reparto por isla provisional (propuesta) hasta tener el desglose oficial.
- Estancia de 8 noches; consumo de los turistas +10 % (`dem.int.rel.land/onboard/friends` = 1,1).
- Mismo perfil mensual para todos los tipos de carga.
- **Input 1 (residentes):** hoja `sendas` (columna `residents`, 2025–2061) con metadatos en `sendas_meta`.
- **Input 2 (turistas):** g(t) = g_long + (g0 − g_long) · max(0, 1 − t / T), con g0 ~ triangular(1,1 %; 3,7 %; 4,8 %), g_long = 0,66 % y T = 2045 − 2025. Resultado (P50): 336.000 llegadas en 2030, 440.000 en 2050 y 473.000 en 2061, antes de cualquier techo.
- El informe `gls-forecast` incluye las hojas `residentes` y `turistas`.

## Pendiente para cerrar B1 (spec v0.2 §8)
- Parser de manifiestos (pendiente de recibir un ejemplo) y mapeo de sus categorías a las ABG.
- Asignación de la carga de cruceros al puerto de aprovisionamiento (hoy sigue el reparto por isla de la categoría).
- Indicadores adelantados de construcción (hoy, tasa de crecimiento) y obras de la APP aparte.
- Notebook de validación y página del dashboard.
