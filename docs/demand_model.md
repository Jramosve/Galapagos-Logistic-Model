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
python -m gls.reports --comparar high_case base restringido   # forecast año a año de los tres escenarios
python -m gls.transfer 261112   # transfer sheet ALG: outputs/Demand Forecast_Results_261112.xlsx (Montecarlo formulado + Results)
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

## Regresión intensidad–PIB (sensibilidad)
**Especificación (ALG, 11/11/2026).** Crecimiento anual del consumo por habitante equivalente (carga SPTMF / población estática con 8 noches × 1,1) frente al crecimiento real del PIB de Ecuador, 2013–2025.

**Años excluidos y motivo (Javi; 2014 reincorporado el 12/11/2026):**
- 2018: expansión del turismo y del gasto turístico en Galápagos.
- 2023: +23 % de visitantes respecto a 2022.
- 2024: −15 % de visitantes respecto a 2023 y contracción del PIB del 2 %.
- La exclusión es solo para sensibilidad estadística; no modifica la serie histórica.

**Ecuación para proyectar:** g_intensidad = −3,36 % + 1,985 · g_PIB (MCO, n = 9, R² = 0,855). El gráfico de la hoja ajusta la regresión inversa (PIB = 0,431 · consumo + 0,0164): mismo R², otra pendiente; no se invierte a mano.

**Robustez:**
| Muestra | n | R² | Pendiente | Constante | g_intensidad con PIB 2 % |
|---|---|---|---|---|---|
| Selección ALG | 9 | 0,855 | 1,985 | −3,36 % | +0,6 % |
| Selección ALG sin 2020 | 8 | 0,677 | 2,163 | −3,94 % | +0,4 % |
| Selección ALG sin 2020–2021 | 7 | 0,695 | 1,794 | −3,97 % | −0,4 % |
| Todos 2013–2025 | 13 | 0,480 | 1,695 | −0,45 % | +2,9 % |
| Todos sin 2020–2021 | 11 | 0,054 | 0,648 | +1,59 % | +2,9 % |

- 2020 (COVID) es el punto con más palanca: sin él, el R² baja a 0,68.
- Tres de los cuatro años excluidos son desviaciones al alza (2018 +10 puntos, 2023 +13, 2024 +16 respecto al ajuste) y la otra a la baja (2014, −7). Excluirlos baja la constante y la proyección.
- PIB 2021: la fila 16 de la hoja usa 5,0 % y la tabla de la misma hoja 9,8 % (con 9,8 %, R² = 0,92). Pendiente de fijar con el BCE.
- En el modelo: `intensity_driver: gdp` con overrides de `dem.int.gdp.*` (desde el 11/12/2026 no hay YAML de sensibilidad: solo tres escenarios de demanda), coeficientes `dem.int.gdp.*` y senda `gdp_growth` en `sendas` (pendiente: BCE/FMI). El caso base mantiene la tendencia fija `dem.growth.intensity`.

## Estructura del 12/11/2026 (caso base)
**Tráfico = población estática × consumo por habitante**, con el mismo perfil mensual y la composición 2019 para todas las categorías (`driver_mode: total`).

| Pieza | Definición | Parámetros |
|---|---|---|
| Residentes (input 1) | Senda INEC/ALG | `sendas.residents` |
| Turistas (input 2) | Escenario orgánico / limitado / restringido | `dem.vis.*`, hoja `regimenes` |
| Población estática | Residentes + turistas × 8 / 365 × 1,1 | `dem.visitors.stay_nights`, `dem.int.rel.*` |
| Consumo por habitante | g = -2,31% + b · PIB + e; b ~ N(1,818; 0,208); e ~ N(0; 3,1%) | `dem,int,gdp,*`, `sendas,gdp_growth` |

**Tres escenarios de demanda** (Javi, 11/12/2026: High case, Base y Restringido; sustituyen a upside, base y downside del 30/11/2026 con las mismas sendas; no se sortean; Monte Carlo dentro de cada uno, con ruido de nivel del 7,9 %):
| Escenario | 2026–2029 | Desde 2030 | Turistas 2061 (P50) |
|---|---|---|---|
| High case, crecimiento orgánico (`high_case`; turistas `organico`) | 0,5 × 12,9 % = 6,45 %/año | 1,83 × PIB | 683.000 |
| **Base**, crecimiento limitado (`base`; turistas `limitado`, antes «bajo») | 0,80 × PIB | 0,80 × PIB | 407.000 |
| Restringido, crecimiento restringido (`restringido`; turistas `restringido`, antes «limitado») | 0,5 × PIB | 0,5 × PIB | 358.000 |

**Carga de entrada (t; P10 / P50 / P90), consumo por habitante constante:**
| Escenario | 2029 | 2035 | 2045 | 2061 |
|---|---|---|---|---|
| High case (`high_case`) | 92.900 / 94.100 / 95.300 | 98.600 / 102.000 / 105.100 | 106.500 / 114.000 / 121.200 | 114.100 / 129.100 / 144.100 |
| **Base** (`base`) | 89.400 / 90.600 / 91.700 | 92.200 / 95.400 / 98.200 | 96.000 / 102.600 / 108.900 | 100.300 / 113.200 / 125.900 |
| Restringido (`restringido`) | 88.900 / 90.100 / 91.200 | 91.100 / 94.200 / 97.000 | 94.100 / 100.600 / 106.700 | 97.900 / 110.500 / 122.800 |
| Sensibilidad PIB (con 2023; calculada con turismo orgánico, antes del 30/11/2026; sin YAML desde el 11/12/2026) | 91.700 / 104.100 / 119.200 | 108.700 / 129.500 / 156.100 | 127.900 / 163.300 / 208.400 | 138.200 / 188.500 / 249.700 |
| Sensibilidad PIB (sin 2023) | 86.200 / 97.700 / 111.900 | 92.800 / 110.700 / 133.700 | 92.800 / 118.900 / 152.300 | 77.100 / 105.800 / 140.800 |

Dispersión del Monte Carlo: nivel del consumo por habitante (σ 8,4 %) y de los turistas (σ 7,9 %), sorteados una vez por simulación (`dem.mc.noise_rho` = 1: trayectorias suaves) y abiertos progresivamente hasta el final del horizonte (`dem.mc.noise_ramp_years` = 36: cono desde el dato de 2025, σ completa en 2061); el bootstrap de escalas solo reparte la carga entre los meses de cada año.

## Dónde están las simulaciones y cómo validarlas
| Paso | Código |
|---|---|
| Lectura del escenario y del registro | `src/gls/config/scenario.py`, `src/gls/config/demand_workbook.py` |
| Orquestación (llama a B1 con el escenario) | `src/gls/orchestrator.py` → `run_demand` |
| Motor de B1 (todas las simulaciones a la vez, vectorizado con numpy) | `src/gls/demand/block.py` → `run` |
| Sorteos | `stats.py` → `sample` (distribuciones del registro); `block.py` → `level_noise` (nivel del consumo y de los turistas), `visitor_growth` (escenarios de turistas), `intensity_growth` (consumo por habitante), `_bootstrap` (escalas mensuales), `_events`, `_regime` |
| Percentiles (B7) | `src/gls/evaluation/demand_report.py` → `fans` |
| Auditoría | `python -m gls.reports --simulaciones base` → `outputs/simulaciones_base.xlsx`: residentes, turistas y factor de consumo de cada simulación, total del modelo y hoja `verificacion` que recalcula el total con fórmulas de Excel (máx. diferencia en `parametros!B12`) |
| Tests | `tests/test_demand_block.py` (cada capa del Monte Carlo) |



Actualizar el PIB: `python -m gls.config.sources.oxford_economics data/raw/<descarga>.csv --write`.

**Especificación vigente (Javi, 12/11/2026, últimos 10 años):** x = crecimiento del PIB oficial (Oxford Economics/BCE), y = crecimiento del consumo por habitante (población estática con 1,1), 2016–2025 sin 2024: **y = 1,6163x − 0,0085, n = 9, R² = 0,62**. Sin 2023: 1,6277x − 0,0247, R² 0,77 (sensibilidad). Versiones anteriores (2013–2025, PIB de la hoja de ALG) descartadas.

**Auditoría de la regresión (retirada del modelo el 14/12/2026: sin sensibilidades; queda como referencia histórica):** `python -m gls.demand.intensity_regression data/raw/Demand_Forecast.xlsx data/raw/<oxford>.csv` genera `outputs/regresion_consumo_pib.xlsx` con fórmulas nativas de Excel y gráficos con línea de tendencia:
| Regresión | Y | X | Pendiente | Constante | R² |
|---|---|---|---|---|---|
| 1. Gráfico de la hoja de ALG | PIB hoja | Crec. consumo | 0,431 | 0,0164 | 0,855 |
| 2. Para proyectar, PIB de la hoja | Crec. consumo | PIB hoja | 1,985 | −0,0336 | 0,855 |
| 3. Para proyectar, PIB oficial (modelo) | Crec. consumo | PIB Oxford/BCE | 1,697 | −0,0495 | 0,900 |
| 4. Todos los años, PIB oficial | Crec. consumo | PIB Oxford/BCE | 1,346 | −0,0103 | 0,431 |
Modelo: pendiente de la 3 con la constante anclada (−0,0206).

## Pendiente para cerrar B1 (spec v0.2 §8)
- Parser de manifiestos (pendiente de recibir un ejemplo) y mapeo de sus categorías a las ABG.
- Asignación de la carga de cruceros al puerto de aprovisionamiento (hoy sigue el reparto por isla de la categoría).
- Indicadores adelantados de construcción (hoy, tasa de crecimiento) y obras de la APP aparte.
- Notebook de validación y página del dashboard.
