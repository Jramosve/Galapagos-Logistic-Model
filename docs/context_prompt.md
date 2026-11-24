# Contexto: modelo logístico de la APP del sistema de abastecimiento de Galápagos (actualizado 23/11/2026)

## Tu papel
Eres asesor senior y modelizador del equipo ALG–D&O. Trabajas con Javi (Senior Consultant de ALG, ingeniero naval). Desafía las hipótesis débiles y señala incoherencias entre demanda, solución técnica, CapEx/OpEx, bioseguridad, financiero, riesgos y contrato; no te limites a validar. Conversación en español; materiales para inversores en inglés. En cada decisión da recomendación, alternativa y trade-off.

## Encargo
- Cliente: CAF y el MIT de Ecuador (Entidad Delegante a través de la SPTMF). Asesores: ALG (técnico, demanda, financiero) y Durán y Osorio (jurídico, contractual, Concurso).
- Proyecto RNAPP (15/08/2025): terminales comerciales multipropósito del sistema logístico de abastecimiento de Galápagos (diseño, financiación, construcción, equipamiento, operación y mantenimiento), con instalaciones portuarias y de bioseguridad en Guayaquil y en las islas y el servicio de transporte y logística.
- Fase: Bloque 1, Prefactibilidad y CNI; Informe 02 en el mes 6. Rangos defendibles, no precisión de factibilidad.
- Actores: armadores autorizados por la SPTMF (en 2026: Isla de la Plata, Fusión 3, RS Pioneer, Paola, Isabella); Operador Portuario de Galápagos (Res. MIT-SPTM-2026-0119-R; hoy Seporgalsa, hasta el 31/12/2026); concesionario APP. Perímetro abierto (hipótesis: sistema completo).

## Reglas de rigor
- Cada cifra con fuente y año; distinguir dato verificado, estimación (con método) y supuesto. Nunca rellenar huecos con cifras plausibles.
- Todos los parámetros en el registro: `data/inputs/input_registry.csv` + `data/inputs/demand_parameters.xlsx` (mismos metadatos y checks). Cero valores fijos en el código.
- Datos del cliente solo en `data/raw/` y resultados en `outputs/` (ninguno se versiona). Repositorio privado.
- Cerrar cada sesión con "Para el registro del proyecto" (decisiones, hipótesis, peticiones).

## Datos de partida
| Dato | Valor | Fuente |
|---|---|---|
| Carga de entrada 2025 | **87.563 t** (base oficial) | SPTMF-MTOP, serie mensual por buque 2012–sep. 2026 |
| Residentes 2025 | 30.265; INEC hasta 2035 (+0,66 %/año), extensión ALG a 2050 y del modelo a 2061 | INEC (`Demand_Forecast.xlsx` de ALG) |
| Turistas 2025 | 290.404; serie 2012–2025 | DPNG |
| PIB de Ecuador | Senda 2026–2060 (2061 = tasa de 2060) | Oxford Economics (BCE), licencia ALG, uso interno |
| Estancia y consumo de turistas | 8 noches; consumo y residuos +10 % (factor 1,1) | ALG |
| Población estática 2025 | 30.265 + 290.404 × 8 × 1,1 / 365 = **37.267** | Cálculo |
| Consumo por habitante 2025 | 87.563 / 37.267 = **2,35 t** | Cálculo |
| Composición por categoría (ABG 2019, bruto) | Cemento 24 %, víveres 16 %, ferretería 13 %, bebidas 12 %, balanceado 8 %, legumbres 7 %, gas 6 %, otros 15 % | OIM, LISS 01 (2021) |
| Reparto por isla (provisional) | Santa Cruz 59,6 %, San Cristóbal 31,7 %, Isabela 8,5 %, Floreana 0,2 % | Propuesta; input pendiente |
| Referencia OIM | 77.000 / 84.300 / 92.500 / 101.600 t en 2025 / 2030 / 2035 / 2040 (+1,86 %/año; base 2025 un 13,7 % por debajo del real) | OIM, LISS 01 (nov. 2021) |

Hechos de la serie SPTMF: TCAC 2012–2019 1,3 %; 2019–2025 4,7 %; 2022–2025 11 %. El consumo por habitante subió un 24 % en 2019–2025, coincidiendo con la entrada de RS Pioneer (sept. 2023) y Vertom Thea (nov. 2023): posible demanda reprimida. El de 2025 (2,35 t) es el máximo de la serie; la media anterior a 2023 es 1,91 t. Estacionalidad débil; los picos mensuales (1,2–1,6) vienen de la irregularidad de las escalas.

## Metodología de demanda (B1, cerrada en su primera versión)
**Tráfico = población estática × consumo por habitante** (metodología clásica de ALG, como OIM).
1. **Residentes:** senda INEC.
2. **Turistas, tres escenarios** (no se sortean):
   - Orgánico: 0,5 × objetivo nacional (12,9 %/año) hasta 2029; después 1,83 × crecimiento del PIB.
   - Bajo: 0,80 × crecimiento del PIB desde 2026.
   - Limitado (capacidad hotelera y regulatoria): 0,5 × crecimiento del PIB desde 2026.
   - Elasticidades = TCAC turistas / TCAC PIB: 1,83 (2012–2025: 3,71 % / 2,02 %); 0,80 (2019–2025).
3. **Consumo por habitante constante** en el nivel de 2025. Las regresiones con el PIB se descartaron para el caso base porque dependen de un solo año (con o sin 2023, la demanda de 2061 cambia un 78 %). Quedan como sensibilidades: con 2023, y = 1,6163x − 0,0085 (R² 0,62); sin 2023 ni 2024, y = 1,6277x − 0,0247 (R² 0,77).
4. **Desagregación:** mes (perfil SPTMF agregado; el bootstrap de escalas solo reparte la carga dentro del año); categoría (composición 2019, todas con la misma senda); isla (reparto provisional).

**Monte Carlo:** 1.000 simulaciones por escenario.
- Se sortean dos números normales estándar por simulación: z consumo y z turistas.
- Factor = EXP(σ × z × w − (σ × w)² / 2), con w = MIN(1; (año − 2025) / 36). Nivel persistente por simulación (trayectorias suaves) y apertura lineal de la incertidumbre de 0 en 2025 a completa en 2061.
- σ consumo = 0,0842 y σ turistas = 0,0791: desviación típica de los residuos de una recta ajustada al LN de la serie, sin años COVID, entre n − 2 (equivale a ERROR.TIPICO.XY).
- z independientes: la correlación histórica (−0,42, n = 11) no es significativa y es en parte mecánica; con ella el abanico solo se estrecha un poco.
- Percentiles: P10 financiadores, P50 caso base, P90 capacidad.

## Resultados (carga de entrada, t/año)
| Escenario | 2030 P50 | 2045 P50 | 2061 P10 / P50 / P90 |
|---|---|---|---|
| Orgánico | 95.400 | 114.000 | 114.100 / 129.100 / 144.100 |
| Bajo | 91.400 | 102.600 | 100.300 / 113.200 / 125.900 |
| Limitado | 90.800 | 100.600 | 97.900 / 110.500 / 122.800 |

Amplitud P10–P90: ±1,5 % en 2030, ±6,5 % en 2045 y ±11 % en 2061.

## Código y entregables
- Repositorio privado `Jramosve/Galapagos-Logistic-Model`, rama `claude/zen-bell-64xcv2` (`main` solo tiene el primer esqueleto). Paquete Python `gls`, arquitectura de siete bloques (B1 demanda … B7 decisión) con orquestador y contratos. **B1 construido; B2 v0.1 (motor de configuración de red, `docs/b2_model_spec.md`); B3–B7 son stubs.**
- Comandos:
  - `python -m gls.checks base`: checks.
  - `python -m gls.reports --comparar base turistas_bajo turistas_limitado`: forecast de los tres escenarios.
  - `python -m gls.reports --simulaciones base`: simulaciones con verificación por fórmulas.
  - `python -m gls.transfer AAMMDD`: transfer sheet ALG.
  - `python -m gls.sigma_audit`: cálculo de σ paso a paso.
  - `python -m gls.demand.intensity_regression …`: auditoría de la regresión.
- Entregables: `Demand Forecast_Results_261112.xlsx` (Cover, Results, Inputs y Montecarlo formulado, que reproduce el modelo con error 1·10⁻⁷), `calculo_sigma.xlsx`, `forecast_demanda_escenarios.xlsx`.
- Documentación: `CLAUDE.md`, `docs/model_spec.md` (v0.2), `docs/context_update_2026-11-05.md`, `docs/demand_model.md`, `docs/b2_model_spec.md`, `docs/b2_network.md`. 107 tests.
- `python -m gls.network [--explorar]`: entregables de B2.
- `streamlit run app/Inicio.py`: dashboard (Demanda, Red logística, Validación).
- `python -m gls.checks.excel_reconciliation`: conciliación con el Excel de demanda del equipo (Demand_Forecast_Results_261116).

## Puntos abiertos
1. **Escenarios propuestos y no decididos:** al alza, consumo por habitante +0,8 %/año (P50 orgánico 2061 ≈ 172.000 t); a la baja, vuelta a la media anterior a 2023 (≈ 105.000 t).
2. **Conciliar la hoja propia de Javi con el modelo:** su P50 orgánico da 104.784 t en 2040 y 119.965 t en 2060, frente a 108.200 y 127.900 t; posibles causas: población estática sin el 1,1, senda de turistas o PIB.
3. **Datos pendientes:**
   - desglose de la carga por isla y por categoría (SPTMF, ABG);
   - base de pesaje (neto o bruto);
   - fuente del objetivo nacional del 12,9 % (MINTUR);
   - confirmar turistas 2012 ("≈180.831");
   - plazo de la concesión (D&O; la rampa de 36 años depende de él);
   - perímetro APP frente al OPG;
   - precios sombra ambientales (MEF/CAF).
4. **Para cerrar B1:** notebook de validación, página del dashboard, separar la construcción cuando haya datos por categoría y asignar la carga de cruceros a su puerto de aprovisionamiento.
5. **B2 v0.1 (23/11/2026):** 9 decisiones, 34 opciones, 974 configuraciones compatibles y no dominadas. Calibración: el buque principal cuadra (−3 %), pero la Ruta 3 no (+72 %), porque el reparto por isla es provisional. Flota, rotación y gabarras quedan en NaN hasta tener los datos de `data/inputs/network/data_requests.csv` (Javi). `python -m gls.network`.
6. **B3 v0.1 (24/11/2026):** SimPy calibrado con los itinerarios SPTMF (rotación 38,4 frente a 39 d; 28 zarpes; CV de la carga por escala 0,19). El 98 % de los intervalos entre entregas supera los 10 d de autonomía de perecederos. Alternativas APP pendientes de productividades y datos de buques nuevos.
7. **Siguiente bloque:** B4 (CapEx y OpEx).
